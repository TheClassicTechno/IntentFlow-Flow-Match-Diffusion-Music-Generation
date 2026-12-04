"""Real ACE-Step 1.5 backend: manages a persistent worker in the upstream environment.

The worker (``scripts/ace_worker.py``) loads the model once and serves JSON-line
requests. This module never imports torch/acestep and never falls back to a mock: any
failure is returned as a ``failed`` GenerationResult with the upstream error message.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import IO, Any

from .generator import FAILED, OK, GenerationRequest, GenerationResult, validate_audio_file

log = logging.getLogger(__name__)

RESULT_PREFIX = "INTENTFLOW_RESULT "
READY_PREFIX = "INTENTFLOW_READY "
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORKER = REPO_ROOT / "scripts" / "ace_worker.py"


class BackendError(RuntimeError):
    """Raised when the worker cannot be started or dies."""


def default_command(acestep_root: Path, model: str, device: str) -> list[str]:
    """The documented way to run the worker inside upstream's own uv environment."""
    root = str(acestep_root.resolve())
    return [
        "uv", "run", "--project", root, "python", str(DEFAULT_WORKER),
        "--project-root", root, "--config-path", model, "--device", device,
    ]  # fmt: skip


class AceStepBackend:
    """Generator implementation backed by a real ACE-Step worker process."""

    is_mock = False

    def __init__(
        self,
        model: str = "acestep-v15-turbo",
        acestep_root: Path | None = None,
        device: str | None = None,
        command: list[str] | None = None,
        startup_timeout_s: float = 1800.0,
        request_timeout_s: float = 900.0,
        stderr_log: Path | None = None,
    ) -> None:
        root = acestep_root or Path(
            os.environ.get("ACESTEP_ROOT", REPO_ROOT / ".upstream/ACE-Step-1.5")
        )
        self.model = model
        self.name = f"ace-step/{model}"
        self._command = command or default_command(
            Path(root), model, device or os.environ.get("ACESTEP_DEVICE", "auto")
        )
        self._startup_timeout_s = startup_timeout_s
        self._request_timeout_s = request_timeout_s
        self._stderr_log = stderr_log
        self._proc: subprocess.Popen[str] | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._stderr_fh: IO[str] | None = None
        self.ready_info: dict[str, Any] = {}

    # -- lifecycle -----------------------------------------------------------------

    def start(self) -> None:
        """Launch the worker and block until it reports the model is loaded."""
        if self._proc is not None:
            return
        if self._stderr_log is not None:
            self._stderr_log.parent.mkdir(parents=True, exist_ok=True)
            self._stderr_fh = open(self._stderr_log, "a", encoding="utf-8")  # noqa: SIM115
        log.info("starting ACE-Step worker: %s", " ".join(self._command))
        try:
            self._proc = subprocess.Popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self._stderr_fh or subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            raise BackendError(f"could not launch worker {self._command[0]!r}: {exc}") from exc
        threading.Thread(target=self._pump, args=(self._proc.stdout,), daemon=True).start()
        payload = self._await(READY_PREFIX, self._startup_timeout_s)
        if not payload.get("ok"):
            self.close()
            raise BackendError(f"worker failed to initialize: {payload.get('error')}")
        self.ready_info = payload

    def close(self) -> None:
        """Ask the worker to exit; kill it if it does not within a bounded time."""
        proc, self._proc = self._proc, None
        if proc is not None:
            try:
                if proc.poll() is None and proc.stdin:
                    proc.stdin.write(json.dumps({"id": "shutdown", "cmd": "shutdown"}) + "\n")
                    proc.stdin.flush()
                proc.wait(timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait(timeout=10)
        if self._stderr_fh is not None:
            self._stderr_fh.close()
            self._stderr_fh = None

    def __enter__(self) -> AceStepBackend:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- generation ----------------------------------------------------------------

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """Send one request to the worker and validate the audio it writes."""
        request.validate()
        if self._proc is None:
            self.start()
        assert self._proc is not None and self._proc.stdin is not None
        req_id = uuid.uuid4().hex[:12]
        payload = {
            "id": req_id,
            "caption": request.caption,
            "src_audio": str(request.source_path.resolve()),
            "seed": request.seed,
            "output_dir": str(request.output_dir.resolve()),
            "settings": request.settings.to_dict(),
        }
        start = time.perf_counter()
        try:
            self._proc.stdin.write(json.dumps(payload) + "\n")
            self._proc.stdin.flush()
            response = self._await(RESULT_PREFIX, self._request_timeout_s, req_id)
        except (OSError, BackendError) as exc:
            return self._failed(f"worker communication failed: {exc}", start)
        if not response.get("ok"):
            return self._failed(f"upstream error: {response.get('error')}", start, response)

        audio_path = Path(str(response.get("audio_path", "")))
        try:
            sr, seconds = validate_audio_file(audio_path)
        except ValueError as exc:
            return self._failed(f"invalid output: {exc}", start, response)
        meta = {
            "model": self.model,
            "seed_requested": request.seed,
            "seed_used": response.get("seed_used"),
            "sample_rate": sr,
            "duration_s": round(seconds, 3),
            "worker_elapsed_s": response.get("elapsed_s"),
            "time_costs": response.get("time_costs", {}),
        }
        return GenerationResult(
            OK, self.name, False, audio_path=audio_path,
            elapsed_s=time.perf_counter() - start, metadata=meta,
        )  # fmt: skip

    # -- internals -----------------------------------------------------------------

    def _failed(self, error: str, start: float, response: dict | None = None) -> GenerationResult:
        meta = {"model": self.model}
        if response and response.get("traceback"):
            meta["traceback"] = response["traceback"]
        return GenerationResult(
            FAILED, self.name, False, error=error,
            elapsed_s=time.perf_counter() - start, metadata=meta,
        )  # fmt: skip

    def _pump(self, stream: IO[str] | None) -> None:
        if stream is None:
            return
        for line in stream:
            self._lines.put(line.rstrip("\n"))
        self._lines.put(None)  # EOF sentinel: worker exited

    def _await(self, prefix: str, timeout_s: float, req_id: str | None = None) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise BackendError(f"timed out after {timeout_s:.0f}s waiting for worker")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty as exc:
                raise BackendError(f"timed out after {timeout_s:.0f}s waiting for worker") from exc
            if line is None:
                raise BackendError("worker exited unexpectedly (see stderr log)")
            if not line.startswith(prefix):
                continue  # upstream logging on stdout
            try:
                payload = json.loads(line[len(prefix) :])
            except json.JSONDecodeError as exc:
                raise BackendError(f"malformed worker response: {line[:200]}") from exc
            if req_id is None or payload.get("id") == req_id:
                return payload
