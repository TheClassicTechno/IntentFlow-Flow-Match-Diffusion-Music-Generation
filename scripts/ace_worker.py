"""Persistent ACE-Step 1.5 worker. Runs INSIDE the upstream ACE-Step environment.

This file is not imported by ``intentflow``; ``intentflow.ace_backend`` launches it via
``uv run --project $ACESTEP_ROOT python scripts/ace_worker.py ...`` so that upstream's
heavy dependencies (torch, MLX, transformers) stay isolated from IntentFlow's own env.

Protocol (JSON lines):
  stdin : one request object per line
  stdout: lines prefixed with ``INTENTFLOW_RESULT `` carry the JSON response; any other
          stdout lines are upstream logging and are ignored by the client.
The worker prints ``INTENTFLOW_READY {json}`` once the model is loaded.

Only the upstream API documented at the pinned revision is used:
``AceStepHandler.initialize_service`` and ``acestep.inference.generate_music`` with
``GenerationParams`` / ``GenerationConfig`` (docs/en/INFERENCE.md).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

RESULT_PREFIX = "INTENTFLOW_RESULT "
READY_PREFIX = "INTENTFLOW_READY "


def emit(prefix: str, payload: dict) -> None:
    sys.stdout.write(prefix + json.dumps(payload) + "\n")
    sys.stdout.flush()


def load_handler(project_root: str, config_path: str, device: str):
    from acestep.handler import AceStepHandler

    handler = AceStepHandler()
    status, ok = handler.initialize_service(
        project_root=project_root, config_path=config_path, device=device
    )
    if not ok:
        raise RuntimeError(f"initialize_service failed: {status}")
    return handler, status


def run_request(handler, req: dict) -> dict:
    from acestep.inference import GenerationConfig, GenerationParams, generate_music

    settings = req["settings"]
    params = GenerationParams(
        task_type=settings["task_type"],
        src_audio=req["src_audio"],
        caption=req["caption"],
        lyrics="[Instrumental]",
        instrumental=True,
        inference_steps=settings["inference_steps"],
        shift=settings["shift"],
        infer_method=settings["infer_method"],
        audio_cover_strength=settings["audio_cover_strength"],
        cover_noise_strength=settings["cover_noise_strength"],
        thinking=False,  # LM is skipped for cover anyway; keep explicit
        seed=req["seed"],
    )
    config = GenerationConfig(
        batch_size=1,
        use_random_seed=False,
        seeds=[req["seed"]],
        audio_format=settings["audio_format"],
    )
    out_dir = Path(req["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    result = generate_music(handler, None, params, config, save_dir=str(out_dir))
    elapsed = time.perf_counter() - start
    if not result.success or not result.audios:
        return {"ok": False, "error": result.error or result.status_message, "elapsed_s": elapsed}
    audio = result.audios[0]
    return {
        "ok": True,
        "audio_path": audio["path"],
        "sample_rate": audio.get("sample_rate"),
        "seed_used": audio.get("params", {}).get("seed"),
        "elapsed_s": elapsed,
        "time_costs": result.extra_outputs.get("time_costs", {}),
        "status_message": result.status_message,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--config-path", default="acestep-v15-turbo")
    ap.add_argument("--device", default="auto")
    args = ap.parse_args()

    t0 = time.perf_counter()
    try:
        handler, status = load_handler(args.project_root, args.config_path, args.device)
    except Exception as exc:  # report init failure to the client, then exit non-zero
        emit(READY_PREFIX, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return 1
    emit(READY_PREFIX, {"ok": True, "status": status, "load_s": time.perf_counter() - t0})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            if req.get("cmd") == "shutdown":
                emit(RESULT_PREFIX, {"id": req_id, "ok": True, "shutdown": True})
                return 0
            response = run_request(handler, req)
        except Exception as exc:  # one bad request must not kill the session silently
            response = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(limit=5),
            }
        response["id"] = req_id
        emit(RESULT_PREFIX, response)
    return 0


if __name__ == "__main__":
    sys.exit(main())
