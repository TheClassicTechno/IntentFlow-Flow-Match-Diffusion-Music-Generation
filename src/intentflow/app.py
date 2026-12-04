"""Minimal local Gradio demo (optional: ``pip install -e '.[ui]'``).

Two tabs:
* Live session - apply requests one at a time; shows active constraints, what changed,
  clarifications, the exact prompt, metrics (with unknowns) and the latest audio.
  Backend is chosen explicitly: real local ACE-Step or the TEST-ONLY mock.
* Saved pilot - browse cached pilot runs side by side (no generation).

Runs on 127.0.0.1 with no public share link.
"""

from __future__ import annotations

import shutil
import threading
import uuid
from pathlib import Path
from typing import Any

import soundfile as sf

from .generator import GenerationSettings, Generator, MockGenerator
from .prompting import PromptMode
from .workflow import Session, read_json

REPO_ROOT = Path(__file__).resolve().parents[2]
SESSIONS_DIR = REPO_ROOT / "results" / "sessions"
RUNS_DIR = REPO_ROOT / "results" / "runs"
DEFAULT_ORIGINAL = REPO_ROOT / "examples" / "synthetic_melody_100bpm.wav"
DEFAULT_BASE = "instrumental solo piano piece"

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MIN_SECONDS, MAX_SECONDS = 5.0, 60.0
ALLOWED_SUFFIXES = {".wav", ".flac", ".mp3", ".ogg"}

REAL, MOCK = "real (local ACE-Step)", "mock (TEST ONLY - not music)"

_generation_lock = threading.Lock()  # one generation at a time
_real_backend: Generator | None = None


class UploadError(ValueError):
    """Raised for an unacceptable uploaded recording."""


def validate_upload(path: Path, dest_dir: Path) -> Path:
    """Check type/size/duration and copy to a safe generated filename in ``dest_dir``."""
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise UploadError(f"unsupported file type {path.suffix!r}")
    if path.stat().st_size > MAX_UPLOAD_BYTES:
        raise UploadError("file larger than 20 MB")
    try:
        info = sf.info(str(path))
    except Exception as exc:  # soundfile raises format-specific errors
        raise UploadError(f"could not decode audio: {exc}") from exc
    if not MIN_SECONDS <= info.duration <= MAX_SECONDS:
        raise UploadError(
            f"duration {info.duration:.1f}s outside {MIN_SECONDS:.0f}-{MAX_SECONDS:.0f}s"
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe = dest_dir / f"original_{uuid.uuid4().hex[:8]}{path.suffix.lower()}"
    shutil.copyfile(path, safe)
    return safe


def constraint_rows(session: Session) -> list[list[Any]]:
    return [[c.key, str(c.value), c.priority.value, c.provenance_turn]
            for c in session.state.constraints]  # fmt: skip


def metric_rows(metrics: list[dict[str, Any]]) -> list[list[Any]]:
    return [[m["name"], m["status"] + (" (diagnostic)" if m.get("diagnostic_only") else ""),
             m.get("value"), m.get("target"), m["explanation"]] for m in metrics]  # fmt: skip


def get_generator(mode: str) -> Generator:
    global _real_backend
    if mode == MOCK:
        return MockGenerator()
    if _real_backend is None:
        from .ace_backend import AceStepBackend

        _real_backend = AceStepBackend(stderr_log=SESSIONS_DIR / "worker_stderr.log")
    return _real_backend


def start_session(upload: str | None, mode: str) -> tuple[str, str, str]:
    """Create a new isolated session; returns (session_dir, original_path, status)."""
    sid = uuid.uuid4().hex[:12]
    root = SESSIONS_DIR / sid
    original = DEFAULT_ORIGINAL
    if upload:
        original = validate_upload(Path(upload), root / "input")
    Session.create(root, original, DEFAULT_BASE, PromptMode.STRUCTURED, GenerationSettings(),
                   seed_base=20261204, is_mock=(mode == MOCK), session_id=sid)  # fmt: skip
    label = "MOCK session (test only)" if mode == MOCK else "real ACE-Step session"
    return str(root), str(original), f"New {label}: {sid}"


def apply_request(session_dir: str, request: str, mode: str) -> dict[str, Any]:
    """Run one turn and return everything the UI displays."""
    session = Session.load(Path(session_dir))
    with _generation_lock:
        record = session.step(request, get_generator(mode))
    gen = record.generation or {}
    if record.outcome_status in ("clarification", "rejected"):
        status = f"Needs clarification - nothing generated: {record.message}"
    elif not record.generated:
        status = f"Generation FAILED (state not advanced): {gen.get('error')}"
    else:
        tag = "MOCK OUTPUT (not music)" if gen.get("is_mock") else "real ACE-Step output"
        status = f"Turn {record.turn}: {tag}, {gen.get('elapsed_s')}s"
    return {
        "status": status,
        "audio": gen.get("audio_path") if record.generated else None,
        "constraints": constraint_rows(session),
        "changes": record.changes,
        "prompt": (record.prompt or {}).get("caption", ""),
        "metrics": metric_rows(record.metrics),
    }


def list_runs() -> list[str]:
    if not RUNS_DIR.is_dir():
        return []
    return sorted((p.name for p in RUNS_DIR.iterdir() if (p / "manifest.json").is_file()),
                  reverse=True)  # fmt: skip


def run_table(run_name: str) -> tuple[str, list[list[Any]]]:
    """Summary markdown and per-turn audio paths for a saved run."""
    run = RUNS_DIR / run_name
    summary = (run / "pilot_summary.md").read_text() if (run / "pilot_summary.md").is_file() else ""
    rows = []
    for rec_path in sorted(run.glob("*/*/turn_*/record.json")):
        rec = read_json(rec_path)
        rows.append([rec["arm"], rec["turn"], rec["request_text"], rec["generation"]["audio_path"]])
    return summary, rows


def build_app():  # pragma: no cover - UI wiring, exercised manually
    import gradio as gr

    with gr.Blocks(title="IntentFlow") as demo:
        gr.Markdown(
            "# IntentFlow\nIterative music editing with persistent creative constraints "
            "(ACE-Step 1.5 cover). The original is immutable; each turn edits the previous "
            "output. Metrics marked *unknown* are not verified."
        )
        with gr.Tab("Live session"):
            session_dir = gr.State("")
            with gr.Row():
                upload = gr.Audio(label="Original (blank = synthetic demo melody)", type="filepath")
                mode = gr.Radio([REAL, MOCK], value=REAL, label="Backend")
            new_btn = gr.Button("Start new session")
            status = gr.Markdown()
            original_audio = gr.Audio(label="Original (immutable)", interactive=False)
            request = gr.Textbox(label="Editing request", placeholder="Add strings, keep the "
                                 "original melody at 100 BPM")  # fmt: skip
            go = gr.Button("Apply edit", variant="primary")
            latest = gr.Audio(label="Latest output", interactive=False)
            with gr.Row():
                constraints = gr.Dataframe(headers=["constraint", "value", "priority", "turn"],
                                           label="Active creative state")  # fmt: skip
                changes = gr.JSON(label="What changed this turn")
            prompt = gr.Textbox(label="Exact prompt sent to the model", interactive=False)
            metrics = gr.Dataframe(headers=["metric", "status", "value", "target", "explanation"],
                                   label="Checks (unknown = not verified)")  # fmt: skip

            def on_new(up, m):
                try:
                    sdir, orig, msg = start_session(up, m)
                except UploadError as exc:
                    return "", None, f"Upload rejected: {exc}", [], {}, "", []
                return sdir, orig, msg, [], {}, "", []

            def on_go(sdir, text, m):
                if not sdir:
                    sdir, _, _ = start_session(None, m)
                out = apply_request(sdir, text, m)
                return (sdir, out["status"], out["audio"], out["constraints"], out["changes"],
                        out["prompt"], out["metrics"])  # fmt: skip

            new_btn.click(on_new, [upload, mode],
                          [session_dir, original_audio, status, constraints, changes, prompt,
                           metrics])  # fmt: skip
            go.click(
                on_go,
                [session_dir, request, mode],
                [session_dir, status, latest, constraints, changes, prompt, metrics],
            )

        with gr.Tab("Saved pilot"):
            runs = gr.Dropdown(choices=list_runs(), label="Pilot run (cached; no generation)")
            summary = gr.Markdown()
            table = gr.Dataframe(headers=["arm", "turn", "request", "audio path"])
            pick = gr.Textbox(label="Audio path to play")
            player = gr.Audio(interactive=False)
            runs.change(run_table, runs, [summary, table])
            pick.submit(lambda p: p if p and Path(p).resolve().is_relative_to(RUNS_DIR) else None,
                        pick, player)  # fmt: skip
    return demo


def main() -> None:  # pragma: no cover
    allowed = [str(REPO_ROOT / "results"), str(REPO_ROOT / "examples")]
    demo = build_app().queue(default_concurrency_limit=1)
    demo.launch(server_name="127.0.0.1", share=False, allowed_paths=allowed)


if __name__ == "__main__":  # pragma: no cover
    main()
