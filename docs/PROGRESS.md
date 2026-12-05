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
- **Original audio:** synthetic originals in `examples/` (additive tones, not human performances) plus
  the author's own piano recording (first 30 s, ~108 BPM), used with the author's consent. The
  recording and all generated audio stay local (excluded from git); only metadata is committed.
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

Final check (2026-12-04 ~05:20 PST): `python -m pytest -q -m "not real"` -> **128 passed**;
`INTENTFLOW_REAL_TESTS=1 python -m pytest -q -m real` -> **1 passed** (163 s, real ACE-Step);
`ruff check .` -> clean; `ruff format --check .` -> clean (28 files). No worker processes left running.

## Real inference status
- **Smoke test: PASSED (real, local, 2026-12-04 03:23 PST).** Checkpoints (9.4 GB) auto-downloaded
  from HuggingFace `ACE-Step/Ace-Step1.5`. Worker status: model on `mps`, MLX DiT + MLX VAE active,
  float32. Load 620 s (incl. download). One cover generation (seed 1234, caption
  "instrumental solo piano piece, with strings..."): pipeline 46.7 s (diffusion 34.6 s = 4.3 s/step,
  VAE decode 12.1 s), 87.4 s wall. Output: 20.2 s, 48 kHz stereo, peak 0.89, decodes.
  Tempo check: 99.4 BPM vs 100 -> pass. Chroma vs original: 0.694 (diagnostic).
  Whether strings are audible: **unknown (not yet listened to)**.
- Command (equivalent to `intentflow smoke --real`): worker run directly via
  `uv run --project .upstream/ACE-Step-1.5 python scripts/ace_worker.py --project-root ... --device auto`.

## Real pilot runs (all local, $0, every run reported)
| Run | Scope | Edits | Status | Sanitized artifacts |
|---|---|---|---|---|
| pilot-v1 (11:24Z) | C major 100 BPM x {latest_only, structured} | 6/6 | complete | `results/pilot-v1/` |
| pilot-v2 (11:36Z) | A minor 84 + D major 120 x {latest_only, structured} | 12/12 | complete | `results/pilot-v2/` |
| pilot-fullhistory (11:54Z) | C major x {full_history} (separate process) | 3/3 | complete | `results/pilot-fullhistory/` |
| pilot-3arm (12:12Z) | C major x all 3 arms in one process | 9/9 | complete | `results/pilot-3arm/` |
| pilot-user-assign8 (13:53Z) | author's piano recording (~108 BPM) x all 3 arms | 9/9 | complete | `results/pilot-user-assign8/` |

Mean wall time per edit ~79 s (pilot-v1). Model load after download ~60-120 s.

### Reproducibility finding (corrected after pilot-3arm)
- Within one worker process, identical requests (caption, seed, source hash, settings) are
  byte-identical (every paired turn-1 across arms in v1, v2, 3arm).
- Across processes: pilot-fullhistory (11:54Z) and pilot-3arm reproduce each other **byte-for-byte**
  for all three full-history turns (`3bd061cd50`, `c650ae46f6`, `5e3ad74c0e`), and pilot-3arm's
  turn 1 equals pilot-fullhistory's turn 1 for all arms.
- **pilot-v1 is the outlier**: its turn-1 output (`938ccd8e0b`, tempo est. 184.6) differs from
  every later process given identical inputs (99.4 BPM). pilot-v1 was the first process after
  checkpoint download/model-code sync; the cause is NOT diagnosed. An earlier version of this log
  (commit ffb2c19 message) wrongly concluded outputs differ across all processes.
- Consequence: pilot-v1 later turns are not comparable with pilot-3arm (different T1 source).
  Within-run arm comparisons remain matched.

Timing note: pilot-3arm edits took 66-119 s each in the worker log, but the run took ~55 min overall
because of heavy memory swapping on the machine (other applications); no failures occurred.

## Next actions
1. Human listening with `intentflow listening-sheet <run>` (instruments/mood are unverified).
2. Record the listening judgments (sheets are still blank as of 2026-12-05).
3. Repeat runs with several seeds per arm to estimate run-to-run variance before any comparison.

## Acceptance gates (PROMPTS.md final checklist)
| Gate | Status |
|---|---|
| Real pretrained generation (not mock) | PASS: 39 real edits + smoke + real pytest |
| >=1 three-turn sequence from original, outputs + metadata saved | PASS: 13 trajectories |
| State persistence, override/removal/conflict, unit tests | PASS (CPU tests; real runs had no removals) |
| Matched latest-only vs structured comparison | PASS: 3 compositions (+ full-history on 1) |
| Objective diagnostic + unknown/error handling tested | PASS: tempo check, chroma diagnostic, calibrated |
| CPU tests + lint executed and recorded | PASS |
| README reproducible; no secrets/weights/private audio committed | PASS (paths sanitized; synthetic audio only) |
| Cloud spend/shutdown | N/A: $0, no cloud resources created; local worker exits after each run |
| Instruments/mood acoustic adherence | NOT VERIFIED: needs human listening (blinded sheets generated locally) |
| Gradio UI | builds; live UI click-through not manually exercised by the agent |

## Supported Eos wording
Real functionality exists, so the planned sentence is supported as a description of purpose:
"I've started building IntentFlow, a flow-matching music generation prototype extending my
agent-memory research to preserving artistic intent across iterative edits." Do not claim the
method improves adherence: the tempo observation is preliminary (n=8 per arm, synthetic audio).
