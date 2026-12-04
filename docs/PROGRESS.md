# IntentFlow progress log

Read this first when resuming. Facts only; unverified items are marked.

## Decisions
- **Runtime/provider:** real inference runs **locally on the developer's Apple M5 (24 GB, MPS + MLX)**
  using upstream's documented macOS support. Cloud spend so far: **$0**. Modal is configured on the
  machine but unused; VESSL CLI not installed. No cloud resources were provisioned.
- **Upstream:** ACE-Step 1.5, commit `ca1e85fe9430179831e6bc6be790c332190a3866` (2026-08-29), cloned to
  `.upstream/ACE-Step-1.5` (gitignored) with its own `uv sync --python 3.11` environment and `uv.lock`.
- **Model/task:** `acestep-v15-turbo` DiT, task `cover`, 8 steps, shift 3.0 (upstream turbo
  recommendation), ODE sampler, `audio_cover_strength=1.0`, `cover_noise_strength=0.2` (upstream
  Gradio cover default), 1 candidate, fixed seeds. The 5Hz LM is skipped for cover upstream; we pass
  `llm_handler=None` and `thinking=False`.
- **Isolation:** IntentFlow (Python 3.11 `.venv`) never imports torch/acestep. `ace_backend.py` launches
  `scripts/ace_worker.py` inside upstream's env (`uv run --project ...`) and talks JSON lines.
- **Original audio:** no user recording supplied yet, so `examples/synthetic_melody_100bpm.wav` is a
  synthetic original 8-bar tune rendered with additive tones (100 BPM, 20.2 s). It is **not** a human
  performance. Replace it with a user-owned recording for the real showcase.
- **Prompt fairness:** all arms share one caption template; constraints only via caption text (no arm
  sets BPM/key metadata fields). Latest-only = constraints of latest request; structured = active
  state; full-history = naive concatenation of every turn's constraints plus all raw requests.
- **Evaluation target:** every arm is scored against the same intended cumulative state.
- **Source policy:** previous output of the same arm (original on turn 1); sources diverge by design.
- **BPM validity range:** 40-220.

## Completed (with evidence)
| Step | Commit | Tests |
|---|---|---|
| Schemas + pure memory | 486d322 | 26 passed |
| Rule + structured parser | 4b885f4 | 62 passed |
| Prompt rendering (3 arms) | 06b4387 | 71 passed |
| Generator protocol, mock, real worker adapter, synthetic original | 0cc5416 | 81 passed |
| Verifier (tempo, diagnostic chroma, manual unknowns) | 4e95e4e | 95 passed |
| Transactional Session workflow | cf732da | 106 passed |
| Pilot runner, summary, CLI | 77a80be | 116 passed |
| Gradio demo, opt-in real test | 5cafb01 | 122 passed, 1 skipped |

Latest full check: `python -m pytest -q` -> 122 passed, 1 skipped (real test, opt-in);
`ruff check .` -> clean; `ruff format --check .` -> clean.

## Real inference status
- Smoke test: IN PROGRESS (checkpoint auto-download from HuggingFace `ACE-Step/Ace-Step1.5`).

## Next actions
1. Finish smoke test; listen/inspect output, record timing, tune cover strength only if output is unusable.
2. Real pilot: 1 composition x 2 arms x 3 turns = 6 edits (`pilot --real --max-edits 6`).
3. README results section from actual artifacts; final audit.
