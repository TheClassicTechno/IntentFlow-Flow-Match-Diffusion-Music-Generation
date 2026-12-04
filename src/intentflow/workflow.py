"""Session orchestration and per-arm artifact persistence.

A ``Session`` is one user/arm editing trajectory over an immutable original
recording. Each ``step`` is a transaction:

1. parse the request and apply it to the creative state (pure);
2. if clarification/rejection is needed: record it, do NOT generate;
3. render the arm's prompt and generate from the previous output of THIS session
   (the original on turn 1) with the scheduled seed;
4. only if generation succeeds: evaluate, write the turn record and commit the new
   state. A failed generation is logged and neither advances the state nor the
   audio chain.

All metadata files are written atomically (temp file + rename) and turn directories
are never overwritten.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .generator import GenerationRequest, GenerationSettings, Generator, sha256_file
from .memory import PatchOutcome, apply_patch, new_state
from .planner import InstructionParser, RuleParser
from .prompting import PromptMode, render
from .schemas import CreativeState, InstructionPatch, MetricResult, Operation, Priority
from .verifier import evaluate

SESSION_SCHEMA = "intentflow.session/1"
SOURCE_POLICY = "previous_output_same_arm"

Evaluator = Callable[[Path, Path, CreativeState], list[MetricResult]]


def atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON to ``path`` atomically so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=False, default=str)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def git_commit() -> str | None:
    """Current IntentFlow git commit, for reproducibility metadata."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5,
            cwd=Path(__file__).resolve().parent,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() or None


def patch_from_dict(data: dict[str, Any]) -> InstructionPatch:
    """Rebuild an applied patch from its persisted form."""
    from .schemas import OpType

    ops = tuple(
        Operation(
            OpType(o["op"]),
            o.get("key"),
            o.get("value"),
            Priority(o["priority"]),
            bool(o.get("force", False)),
        )  # fmt: skip
        for o in data["operations"]
    )
    return InstructionPatch(data["request_text"], ops, data.get("clarification"), data["parser"])


@dataclass
class TurnRecord:
    """Everything needed to audit and reproduce one turn."""

    session_id: str
    arm: str
    turn: int
    request_text: str
    patch: dict[str, Any]
    outcome_status: str
    message: str = ""
    changes: dict[str, list[str]] = field(default_factory=dict)
    prompt: dict[str, Any] | None = None
    source_path: str | None = None
    source_sha256: str | None = None
    seed: int | None = None
    settings: dict[str, Any] | None = None
    generation: dict[str, Any] | None = None
    output_sha256: str | None = None
    metrics: list[dict[str, Any]] = field(default_factory=list)
    state_after: dict[str, Any] | None = None
    created_at: str = field(default_factory=now_iso)

    @property
    def generated(self) -> bool:
        return bool(self.generation and self.generation.get("status") == "ok")

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


class SessionError(RuntimeError):
    """Raised for invalid session setup or integrity violations."""


class Session:
    """One persistent editing trajectory for a single arm."""

    def __init__(self, root: Path, config: dict[str, Any], state: CreativeState,
                 patches: list[InstructionPatch]) -> None:  # fmt: skip
        self.root = root
        self.config = config
        self.state = state
        self.patches = patches

    # -- construction --------------------------------------------------------------

    @classmethod
    def create(
        cls,
        root: Path,
        original: Path,
        base_description: str,
        arm: PromptMode,
        settings: GenerationSettings,
        seed_base: int,
        is_mock: bool,
        session_id: str | None = None,
    ) -> Session:
        """Create a new session directory; refuses to reuse an existing one."""
        if root.exists() and any(root.iterdir()):
            raise SessionError(f"session directory already exists and is not empty: {root}")
        if not original.is_file():
            raise SessionError(f"original audio not found: {original}")
        sid = session_id or uuid.uuid4().hex[:12]
        sha = sha256_file(original)
        config = {
            "schema": SESSION_SCHEMA,
            "session_id": sid,
            "arm": arm.value,
            "original_path": str(original.resolve()),
            "original_sha256": sha,
            "base_description": base_description,
            "settings": settings.to_dict(),
            "seed_base": seed_base,
            "seed_schedule": "seed_base + turn_index",
            "source_policy": SOURCE_POLICY,
            "is_mock": is_mock,
            "created_at": now_iso(),
            "intentflow_commit": git_commit(),
        }
        state = new_state(sid, original.name, sha)
        session = cls(root, config, state, [])
        root.mkdir(parents=True, exist_ok=True)
        atomic_write_json(root / "session.json", config)
        session._save_state()
        return session

    @classmethod
    def load(cls, root: Path) -> Session:
        """Resume a session from disk."""
        config = read_json(root / "session.json")
        if config.get("schema") != SESSION_SCHEMA:
            raise SessionError(f"unsupported session schema in {root}")
        state = CreativeState.from_dict(read_json(root / "state.json"))
        patches = [patch_from_dict(p) for p in read_json(root / "patches.json")]
        return cls(root, config, state, patches)

    # -- properties ----------------------------------------------------------------

    @property
    def arm(self) -> PromptMode:
        return PromptMode(self.config["arm"])

    @property
    def original(self) -> Path:
        return Path(self.config["original_path"])

    @property
    def settings(self) -> GenerationSettings:
        return GenerationSettings(**self.config["settings"])

    def current_source(self) -> Path:
        """Previous successful output of this session, or the original on turn 1."""
        records = self.records()
        for rec in reversed(records):
            if rec.get("generated"):
                return Path(rec["generation"]["audio_path"])
        return self.original

    def records(self) -> list[dict[str, Any]]:
        """Persisted successful turn records, in order."""
        out = []
        for turn in range(1, self.state.turn_index + 1):
            path = self.root / f"turn_{turn:02d}" / "record.json"
            if path.is_file():
                out.append(read_json(path))
        return out

    # -- the transaction -----------------------------------------------------------

    def step(
        self,
        request_text: str,
        generator: Generator,
        parser: InstructionParser | None = None,
        evaluator: Evaluator | None = evaluate,
        patch: InstructionPatch | None = None,
    ) -> TurnRecord:
        """Run one editing turn (see module docstring)."""
        if generator.is_mock != self.config["is_mock"]:
            raise SessionError(
                "backend type mismatch: this session was created for "
                f"{'mock' if self.config['is_mock'] else 'real'} generation"
            )
        if sha256_file(self.original) != self.config["original_sha256"]:
            raise SessionError("original audio changed on disk; refusing to continue")

        patch = patch or (parser or RuleParser()).parse(request_text)
        outcome: PatchOutcome = apply_patch(self.state, patch)
        turn = self.state.turn_index + 1
        base = {
            "session_id": self.config["session_id"],
            "arm": self.arm.value,
            "turn": turn,
            "request_text": request_text,
            "patch": patch.to_dict(),
            "outcome_status": outcome.status,
            "message": outcome.message,
        }
        if not outcome.should_generate:
            record = TurnRecord(**base)
            self._log_attempt(record)
            return record

        prompt = render(self.arm, self.config["base_description"], outcome.state,
                        [*self.patches, patch])  # fmt: skip
        source = self.current_source()
        seed = int(self.config["seed_base"]) + turn
        turn_dir = self.root / f"turn_{turn:02d}"
        if (turn_dir / "record.json").exists():
            raise SessionError(f"refusing to overwrite existing turn record: {turn_dir}")
        request = GenerationRequest(prompt.caption, source, seed, self.settings, turn_dir)
        result = generator.generate(request)

        record = TurnRecord(
            **base,
            changes=outcome.summary(),
            prompt=prompt.to_dict(),
            source_path=str(source),
            source_sha256=sha256_file(source),
            seed=seed,
            settings=self.settings.to_dict(),
            generation=result.to_dict(),
        )
        if not result.ok or result.audio_path is None:
            self._log_attempt(record)
            return record

        record.output_sha256 = sha256_file(result.audio_path)
        if evaluator is not None:
            record.metrics = [m.to_dict() for m in evaluator(result.audio_path, self.original,
                                                              outcome.state)]  # fmt: skip
        record.state_after = outcome.state.to_dict()
        payload = record.to_dict() | {"generated": True}
        atomic_write_json(turn_dir / "record.json", payload)
        # Commit only after the record is safely on disk.
        self.state = outcome.state
        self.patches.append(patch)
        self._save_state()
        return record

    # -- persistence ---------------------------------------------------------------

    def _save_state(self) -> None:
        atomic_write_json(self.root / "state.json", self.state.to_dict())
        atomic_write_json(self.root / "patches.json", [p.to_dict() for p in self.patches])

    def _log_attempt(self, record: TurnRecord) -> None:
        """Persist a non-committed attempt (clarification, rejection or failure)."""
        stamp = f"{time.time_ns()}"
        atomic_write_json(self.root / "attempts" / f"turn_{record.turn:02d}_{stamp}.json",
                          record.to_dict() | {"generated": False})  # fmt: skip
