"""Matched pilot: the same compositions and requests run through each prompt arm.

Every arm uses the same original, request sequence, generation settings, seed
schedule, source policy (previous output of the same arm) and single-candidate,
no-retry policy. Nothing is regenerated selectively; failures are recorded.
"""

from __future__ import annotations

import csv
import io
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .generator import GenerationSettings, Generator
from .prompting import PromptMode
from .verifier import evaluate
from .workflow import (
    SOURCE_POLICY,
    Evaluator,
    Session,
    atomic_write_json,
    git_commit,
    now_iso,
    read_json,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class PilotConfigError(ValueError):
    """Raised for an invalid pilot configuration or exceeded edit budget."""


@dataclass(frozen=True)
class Composition:
    id: str
    path: Path
    base_description: str
    requests: tuple[str, ...]
    known_bpm: int | None
    provenance: str


@dataclass(frozen=True)
class PilotConfig:
    label: str
    base_seed: int
    arms: tuple[PromptMode, ...]
    settings: GenerationSettings
    compositions: tuple[Composition, ...]

    @property
    def planned_edits(self) -> int:
        return sum(len(c.requests) for c in self.compositions) * len(self.arms)

    @classmethod
    def load(cls, path: Path) -> PilotConfig:
        data = read_json(path)
        try:
            comps = tuple(
                Composition(
                    id=c["id"],
                    path=(REPO_ROOT / c["path"]).resolve(),
                    base_description=c["base_description"],
                    requests=tuple(c["requests"]),
                    known_bpm=c.get("known_bpm"),
                    provenance=c["provenance"],
                )
                for c in data["compositions"]
            )
            config = cls(
                label=data["label"],
                base_seed=int(data["base_seed"]),
                arms=tuple(PromptMode(a) for a in data["arms"]),
                settings=GenerationSettings(**data.get("settings", {})),
                compositions=comps,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise PilotConfigError(f"invalid pilot config {path}: {exc}") from exc
        if not comps or not config.arms:
            raise PilotConfigError("pilot needs at least one composition and one arm")
        for comp in comps:
            if not comp.path.is_file():
                raise PilotConfigError(f"composition audio not found: {comp.path}")
        return config


def plan_text(config: PilotConfig, seconds_per_edit: float | None) -> str:
    """Human-readable dry-run plan."""
    lines = [
        f"Pilot '{config.label}': {len(config.compositions)} composition(s) x "
        f"{len(config.arms)} arm(s) -> {config.planned_edits} generated edits",
        f"Arms: {', '.join(a.value for a in config.arms)}",
        f"Source policy: {SOURCE_POLICY}; 1 candidate per turn; no retries",
        f"Settings: {config.settings.to_dict()}",
    ]
    for comp in config.compositions:
        seeds = [config.base_seed + i + 1 for i in range(len(comp.requests))]
        lines.append(f"- {comp.id} ({comp.provenance}); seeds {seeds}")
        lines.extend(f"    T{i + 1}: {r}" for i, r in enumerate(comp.requests))
    if seconds_per_edit:
        minutes = config.planned_edits * seconds_per_edit / 60
        lines.append(f"Estimated generation time: ~{minutes:.1f} min "
                     f"({seconds_per_edit:.0f}s/edit from smoke test) + model load")  # fmt: skip
    else:
        lines.append("Estimated generation time: unknown (no smoke timing supplied)")
    lines.append("Cost: local Apple Silicon inference = $0 cloud spend; "
                 "cloud runs require separate approval")  # fmt: skip
    return "\n".join(lines)


def new_run_dir(root: Path, label: str) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = root / f"{stamp}_{label}"
    if run_dir.exists():
        raise PilotConfigError(f"run directory already exists: {run_dir}")
    return run_dir


def run_pilot(
    config: PilotConfig,
    generator: Generator,
    run_dir: Path,
    max_edits: int,
    evaluator: Evaluator | None = evaluate,
    backend_info: dict[str, Any] | None = None,
    allow_existing_dir: bool = False,
) -> Path:
    """Run every (composition, arm) trajectory and write manifest + summary."""
    if config.planned_edits > max_edits:
        raise PilotConfigError(
            f"pilot plans {config.planned_edits} edits but --max-edits is {max_edits}"
        )
    # The CLI may pre-create run_dir to hold the worker log; never reuse a finished run.
    run_dir.mkdir(parents=True, exist_ok=allow_existing_dir)
    if (run_dir / "manifest.json").exists():
        raise PilotConfigError(f"run directory already contains a pilot: {run_dir}")
    manifest: dict[str, Any] = {
        "schema": "intentflow.pilot/1",
        "label": config.label,
        "created_at": now_iso(),
        "intentflow_commit": git_commit(),
        "backend": generator.name,
        "is_mock": generator.is_mock,
        "backend_info": backend_info or {},
        "source_policy": SOURCE_POLICY,
        "candidates_per_turn": 1,
        "retry_policy": "none",
        "settings": config.settings.to_dict(),
        "base_seed": config.base_seed,
        "arms": [a.value for a in config.arms],
        "compositions": [
            {
                "id": c.id,
                "path": str(c.path),
                "provenance": c.provenance,
                "known_bpm": c.known_bpm,
                "requests": list(c.requests),
            }  # fmt: skip
            for c in config.compositions
        ],
        "trajectories": [],
    }
    atomic_write_json(run_dir / "manifest.json", manifest)

    for comp in config.compositions:
        for arm in config.arms:
            session = Session.create(
                run_dir / comp.id / arm.value, comp.path, comp.base_description, arm,
                config.settings, config.base_seed, generator.is_mock,
                session_id=f"{comp.id}-{arm.value}",
            )  # fmt: skip
            traj = {"composition": comp.id, "arm": arm.value, "turns": [], "status": "complete"}
            for text in comp.requests:
                record = session.step(text, generator, evaluator=evaluator)
                traj["turns"].append({"turn": record.turn, "generated": record.generated,
                                      "status": record.outcome_status,
                                      "error": (record.generation or {}).get("error")})  # fmt: skip
                if not record.generated:
                    traj["status"] = "stopped"  # never continue a broken audio chain
                    break
            manifest["trajectories"].append(traj)
            atomic_write_json(run_dir / "manifest.json", manifest)

    manifest["finished_at"] = now_iso()
    atomic_write_json(run_dir / "manifest.json", manifest)
    write_summary(run_dir)
    return run_dir


# -- summary -------------------------------------------------------------------------

CSV_FIELDS = [
    "composition", "arm", "turn", "request", "generated", "is_mock", "seed", "elapsed_s",
    "new", "carried_over", "overridden", "prompt_coverage", "tempo_status", "tempo_est",
    "tempo_target",
    "chroma_vs_original", "manual_unknown", "caption",
]  # fmt: skip


def prompt_coverage(rec: dict[str, Any]) -> tuple[int, int]:
    """How many intended active constraints (key and value) actually appear in the prompt.

    This measures *state retention in what the model was told*, not acoustic adherence.
    """
    intended = {(c["key"], json.dumps(c["value"])) for c in rec["state_after"]["constraints"]}
    sent = {(k, json.dumps(v)) for k, v in rec["prompt"]["constraint_items"]}
    return len(intended & sent), len(intended)


def collect_rows(run_dir: Path) -> list[dict[str, Any]]:
    """One row per generated turn, read back from the persisted records."""
    manifest = read_json(run_dir / "manifest.json")
    rows = []
    for traj in manifest["trajectories"]:
        session_dir = run_dir / traj["composition"] / traj["arm"]
        for rec_path in sorted(session_dir.glob("turn_*/record.json")):
            rec = read_json(rec_path)
            metrics = {m["name"]: m for m in rec["metrics"]}
            tempo = metrics.get("tempo_bpm", {})
            chroma = metrics.get("chroma_similarity", {})
            manual = [m for m in rec["metrics"] if m["method_version"].startswith("manual")]
            covered, total = prompt_coverage(rec)
            rows.append({
                "composition": traj["composition"],
                "arm": traj["arm"],
                "turn": rec["turn"],
                "request": rec["request_text"],
                "generated": rec["generated"],
                "is_mock": rec["generation"]["is_mock"],
                "seed": rec["seed"],
                "elapsed_s": rec["generation"]["elapsed_s"],
                "new": ";".join(rec["changes"].get("new", [])),
                "carried_over": ";".join(rec["changes"].get("carried_over", [])),
                "overridden": ";".join(rec["changes"].get("overridden", [])),
                "prompt_coverage": f"{covered}/{total}",
                "tempo_status": tempo.get("status"),
                "tempo_est": tempo.get("value"),
                "tempo_target": tempo.get("target"),
                "chroma_vs_original": chroma.get("value"),
                "manual_unknown": len(manual),
                "caption": rec["prompt"]["caption"],
            })  # fmt: skip
    return rows


def _rate(statuses: Sequence[str | None]) -> str:
    passed = sum(s == "pass" for s in statuses)
    failed = sum(s == "fail" for s in statuses)
    other = len(statuses) - passed - failed
    return f"{passed} pass / {failed} fail / {other} unknown-or-n/a (n={len(statuses)})"


def write_summary(run_dir: Path) -> tuple[Path, Path]:
    """Write ``results.csv`` and a descriptive ``pilot_summary.md``."""
    manifest = read_json(run_dir / "manifest.json")
    rows = collect_rows(run_dir)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    csv_path = run_dir / "results.csv"
    csv_path.write_text(buf.getvalue(), encoding="utf-8")

    mock_banner = "**MOCK RUN - not model output; do not report as results.**\n\n" \
        if manifest["is_mock"] else ""  # fmt: skip
    lines = [
        f"# Pilot summary: {manifest['label']}",
        "",
        mock_banner
        + f"Backend: `{manifest['backend']}` | commit `{manifest['intentflow_commit']}` "
        f"| source policy `{manifest['source_policy']}` | 1 candidate, no retries.",
        "",
        "Descriptive only: tiny sample, no significance testing. Unknown is never counted "
        "as pass. Chroma is a pitch-class proxy, not melody verification. Instruments and "
        "mood were not automatically verified (manual listening required). Latest-only is "
        "a weak baseline; it is not evidence against full-history conversation memory.",
        "",
        "`prompt coverage` = intended active constraints actually present in that arm's prompt "
        "(state retention in model input; NOT proof the audio obeys them). `new` / `intended "
        "carry-over` / `overridden` describe the user's cumulative intent, identical across arms.",
        "",
        "| composition | arm | turn | prompt coverage | tempo (est/target) | tempo status "
        "| chroma vs original | new | intended carry-over | overridden |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['composition']} | {r['arm']} | {r['turn']} | {r['prompt_coverage']} | "
            f"{r['tempo_est']}/"
            f"{r['tempo_target']} | {r['tempo_status']} | {r['chroma_vs_original']} | "
            f"{r['new'] or '-'} | {r['carried_over'] or '-'} | {r['overridden'] or '-'} |"
        )
    lines += ["", "## Tempo check by arm (all turns with a tempo target)", ""]
    for arm in manifest["arms"]:
        statuses = [r["tempo_status"] for r in rows if r["arm"] == arm]
        lines.append(f"- {arm}: {_rate(statuses)}")
    stopped = [t for t in manifest["trajectories"] if t["status"] != "complete"]
    lines += ["", "## Failures / stopped trajectories", ""]
    lines += [f"- {t['composition']}/{t['arm']}: {t['turns'][-1]}" for t in stopped] or ["- none"]
    lines += ["", "## Prompts sent", ""]
    lines += [f"- {r['arm']} T{r['turn']}: `{r['caption']}`" for r in rows]
    md_path = run_dir / "pilot_summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, md_path


def _strip_root(obj: Any, root: str) -> Any:
    if isinstance(obj, str):
        return obj.replace(root, "")
    if isinstance(obj, dict):
        return {k: _strip_root(v, root) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_root(v, root) for v in obj]
    return obj


def export_run(run_dir: Path, dest: Path, repo_root: Path = REPO_ROOT) -> Path:
    """Copy a run's summary/CSV/manifest/records to ``dest`` with absolute paths removed.

    Audio is not copied (large; keep local or publish deliberately).
    """
    root = str(repo_root.resolve()) + os.sep
    write_summary(run_dir)
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("pilot_summary.md", "results.csv"):
        (dest / name).write_text(_strip_root((run_dir / name).read_text(), root))
    manifest = read_json(run_dir / "manifest.json")
    info = manifest.get("backend_info") or {}
    manifest["backend_info"] = {"ok": info.get("ok"), "load_s": info.get("load_s"),
                                "status": "paths removed"}  # fmt: skip
    atomic_write_json(dest / "manifest.json", _strip_root(manifest, root))
    records = [read_json(p) for p in sorted(run_dir.glob("*/*/turn_*/record.json"))]
    atomic_write_json(dest / "turn_records.json", _strip_root(records, root))
    return dest


def listening_sheet(run_dir: Path, seed: int = 0) -> tuple[Path, Path]:
    """Write a blinded listening sheet and a separate unblinding key.

    Clips are copied to ``listening/clip_XX.<ext>`` in random order so neither file
    names nor paths reveal the arm; arm/turn live only in ``listening_key.json``.
    The sheet lists the *intended* constraints to judge by ear for each clip.
    """
    import random
    import shutil

    clips = [r for r in (read_json(p) for p in sorted(run_dir.glob("*/*/turn_*/record.json")))
             if r.get("generated")]  # fmt: skip
    random.Random(seed).shuffle(clips)
    out_dir = run_dir / "listening"
    out_dir.mkdir(exist_ok=True)
    lines = [
        "# Blinded listening sheet",
        "",
        "For each clip mark every intended constraint yes / no / unsure, comparing with the "
        "original. Do not open listening_key.json until finished.",
        "",
    ]
    key: dict[str, Any] = {}
    for n, rec in enumerate(clips, start=1):
        src = Path(rec["generation"]["audio_path"])
        clip = out_dir / f"clip_{n:02d}{src.suffix}"
        shutil.copyfile(src, clip)
        key[clip.name] = {"arm": rec["arm"], "turn": rec["turn"],
                          "session_id": rec["session_id"], "source_audio": str(src)}  # fmt: skip
        lines.append(f"## {clip.name}")
        lines += [f"- [ ] {c['key']} = {c['value']}  (yes / no / unsure)"
                  for c in rec["state_after"]["constraints"]]  # fmt: skip
        lines += ["- overall musical quality 1-5: __", ""]
    sheet, key_path = run_dir / "listening_sheet.md", run_dir / "listening_key.json"
    sheet.write_text("\n".join(lines), encoding="utf-8")
    atomic_write_json(key_path, key)
    return sheet, key_path
