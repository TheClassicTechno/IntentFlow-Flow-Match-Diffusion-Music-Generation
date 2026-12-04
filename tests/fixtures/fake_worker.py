"""Fake ACE-Step worker for adapter contract tests (no model, no GPU).

Behaviour is selected by the FAKE_WORKER_MODE env var:
  ok         - write a valid tone wav into output_dir
  upstream   - report an upstream error
  bad_output - report a path that does not exist
  silent     - write an all-zero wav
  init_fail  - fail during initialization
  crash      - exit after ready without answering
"""

import json
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

MODE = os.environ.get("FAKE_WORKER_MODE", "ok")
print("some upstream log line on stdout", flush=True)
if MODE == "init_fail":
    print("INTENTFLOW_READY " + json.dumps({"ok": False, "error": "no checkpoint"}), flush=True)
    sys.exit(1)
print("INTENTFLOW_READY " + json.dumps({"ok": True, "status": "fake"}), flush=True)
log = Path(os.environ["FAKE_WORKER_LOG"]) if os.environ.get("FAKE_WORKER_LOG") else None

for line in sys.stdin:
    req = json.loads(line)
    if log:
        with open(log, "a") as fh:
            fh.write(line)
    if req.get("cmd") == "shutdown":
        print("INTENTFLOW_RESULT " + json.dumps({"id": req["id"], "ok": True}), flush=True)
        break
    if MODE == "crash":
        sys.exit(3)
    out_dir = Path(req["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    resp = {"id": req["id"], "ok": True, "seed_used": req["seed"], "elapsed_s": 0.01}
    if MODE == "upstream":
        resp = {"id": req["id"], "ok": False, "error": "CUDA out of memory"}
    elif MODE == "bad_output":
        resp["audio_path"] = str(out_dir / "missing.wav")
    else:
        sr = 16000
        t = np.arange(sr * 2) / sr
        data = np.zeros_like(t) if MODE == "silent" else 0.3 * np.sin(2 * np.pi * 440 * t)
        path = out_dir / f"fake_{req['seed']}.wav"
        sf.write(str(path), data.astype(np.float32), sr)
        resp["audio_path"] = str(path)
    print("noise between responses", flush=True)
    print("INTENTFLOW_RESULT " + json.dumps(resp), flush=True)
