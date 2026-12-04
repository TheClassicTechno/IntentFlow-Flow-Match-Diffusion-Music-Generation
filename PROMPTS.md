# IntentFlow — Claude Code implementation prompts

Use this file with `CLAUDE.md` in the root of a new or existing IntentFlow repository. Launch Claude Code from that directory. Start with Prompt 0; then run prompts sequentially, reviewing outputs and cost gates. You can paste the master prompt to execute the CPU phases continuously; do not authorize unattended paid resources. All commands below are proposed interfaces to implement, not claims that files already exist.

## Prompt 0 — Kickoff / master execution prompt

```text
Read CLAUDE.md and PROMPTS.md completely. Build IntentFlow v0.1 for the Eos Fellowship: a real pretrained flow-matching music editing pipeline with explicit persistent creative constraints and a small reproducible pilot. We have 10 focused hours and $30 hard cloud-compute cap (target $10–20). Prioritize a working end-to-end demo over research breadth or UI polish.

Inspect git status, current files, Python environment, installed tools and whether Modal or VESSL access is actually available. Do not assume credentials, remote access or existing code. Review the pinned ACE-Step 1.5 documentation and actual API signatures before coding the adapter. Decide the simplest provider/runtime path. Produce a short actionable plan and immediately implement CPU-safe phases 1–3, running tests as you go. Stop for my explicit approval before provisioning or paid inference. Continue with phases 4–7 after approval, subject to budget and time gates. Keep docs/PROGRESS.md updated. Do not merely print proposed code: create/edit files and execute available checks. Avoid unnecessary questions; choose sensible reversible defaults and document them. Never invent successful runs, metrics, user feedback or completed work.

At every phase: inspect existing implementation, make small coherent changes, run targeted tests, then report files changed, actual test results, blockers and next action. Preserve unrelated user changes. If a dependency or backend fails, provide a minimal working fallback with honest status; never silently substitute mock audio for real generated music.
```

## Sprint plan (10 hours total)

| Elapsed | Phase | Exit gate |
|---|---|---|
| 0–0.5 h | Audit and scaffold | CPU environment, plan and tests runnable |
| 0.5–2 h | State and prompts | Pure state machine + tests |
| 2–3 h | Backend and smoke | Verified API adapter; real smoke after approval |
| 3–4 h | Workflow and CLI | Three-turn run with artifacts |
| 4–5.25 h | Metrics | Validated basic checks, unknown handling |
| 5.25–6.5 h | Pilot | One complete paired trajectory; expand if cheap |
| 6.5–7.5 h | UI | Minimal demo if core works |
| 7.5–8.5 h | QA/document | Reproducible README and honest results |
| 8.5–10 h | Buffer | Fix blockers, freeze scope, shutdown |

Timing is a target. Start the real smoke as early as practical after CPU scaffold and approval; do not leave expensive setup until the final hours.

## Prompt 1 — Scaffold and establish clean engineering workflow

```text
Inspect the repository and create a minimal installable Python package using src layout, pyproject.toml, README stub, .gitignore, .env.example, tests and docs/PROGRESS.md. Use Python 3.11 locally if compatible, isolate upstream ACE-Step environment if required. Configure pytest and ruff; document one clean install command for CPU development and separate optional audio/UI/cloud dependencies. Keep model weights, user recordings, run artifacts and credentials out of git by default. Add a minimal CLI help/dry-run command. No GPU downloads or paid calls yet.

Define validated domain objects and protocols for planner/generator/metrics. Make fake generator deterministic and visibly mock-only. Write initial unit tests and integration test scaffold. Run install if allowed, pytest and lint. Record actual outputs; report environment issues. Avoid creating unnecessary empty files. Acceptance: CPU test suite and CLI help work without GPU/network credentials, and repo structure is clean.
```

## Prompt 2 — Creative memory, instruction parsing and tests

```text
Implement the core scientific/product contribution first: versioned CreativeState and pure InstructionPatch application. Use the semantics in CLAUDE.md. Track original source ID, active constraints, locked vs flexible status, provenance turn, overridden/released values and audit trail. Support tempo, preserve melody, instruments and mood. Provide a deterministic structured-input path, and a simple text parser or optional validated LLM adapter only if time permits. Never assume arbitrary natural language is understood; return clarification on unsupported/ambiguous/conflicting requests. Invalid patches are atomic no-ops.

Implement deterministic prompt rendering for latest-only, structured-state, and optional full-history modes. Include explicit instrument removals, current active values and latest requested change; never resurrect superseded values. Keep model-specific formatting at adapter boundary. Write unit tests for initial state, three-turn carry-over, addition/removal, update override, lock conflict, clarification, invalid JSON/BPM, duplicate instruments, omitted fields, no-op, serialization roundtrip, input immutability, session isolation, deterministic rendering and latest-only isolation. Include tests verifying a lock does not silently become unlocked. Run pytest and ruff.

Acceptance example: T1 add strings, preserve melody, target known BPM; T2 nostalgic; T3 add electronic percussion; final state contains all still-active constraints. T4 remove strings; T5 change flexible BPM; both supersede previous values correctly. Report what the parser actually supports. No GPU required.
```

## Prompt 3 — Verify upstream and implement real model adapter

```text
Read actual ACE-Step 1.5 upstream docs/code at a pinned revision. Inspect supported checkpoints, API methods, audio source vs style reference fields, instrumental generation, cover/repaint semantics, source duration, seed handling, output format and timeout behavior. Choose one fast supported checkpoint and one audio-to-audio task (prefer cover) for the pilot. Do not assume a specific method signature from memory. Record exact upstream revision and model IDs and cite docs in README.

Implement a thin real adapter behind the generator protocol. Prefer upstream Python API or a local REST service, whichever is easiest to reproduce in the selected runtime. Use lazy loading, explicit --real mode, seed/config forwarding, source validation, unique artifact paths, result validation, bounded timeouts, actionable errors and metadata. Write mocked adapter contract tests for mapping, missing source, upstream error, invalid output, seed handling and no silent fake fallback. Add a dry-run showing intended commands/requests. If no cloud access exists, prepare exact setup steps without claiming execution.

Before any paid action, show me provider, GPU, actual quoted hourly rate (or mark unverified), maximum lifetime, estimated ancillary costs, planned requests, shutdown method, and ask for approval. Do not provision or call paid APIs until approved. Use only one GPU. Acceptance: CPU adapter contract tests pass and real smoke command is ready; real inference must be separately verified in Prompt 4.
```

## Prompt 4 — Real smoke test and end-to-end workflow

```text
Only after explicit approval: use the selected provider and budget. Prefer VESSL credits if the user has an accessible ready environment; otherwise Modal if already configured. Do not assume access to my account. Use one GPU, enforce lifetime/idle controls and log session start. Set $20 soft threshold, $30 hard total cap with headroom for storage/CPU/API. Download pinned model once; cache where allowed. Smoke-test a short user-owned recording (if absent, create a clearly labeled synthetic/original simple melody fixture with known tempo; never imply it is my performance). Generate one valid audio edit, play or inspect it if possible, save real metadata and validate decodable nonempty output. If setup fails, time-box troubleshooting and try documented upstream CLI/service once; do not burn hours or start a second provider without approval.

Implement workflow and CLI: `smoke`, `edit`, `pilot --dry-run`, and `pilot --real --max-edits N` (or equivalent). Per-arm state and audio chain; turn transaction validates patch then generates; failed turn logs error and does not silently advance source. Store original immutable source, exact prompts, actual parameters/seeds, source/output hashes, elapsed time and status in run manifest; persist each turn atomically. Baseline gets latest prompt only; structured arm gets active state + latest prompt. Both use same initial source, same source policy, same generation settings and matched seeds. Never overwrite prior artifacts. Write CPU fake integration tests including three sequential turns, previous output as source, isolated arms/sessions, failed turn, resume/read manifests, dry-run no real calls. A real smoke test is opt-in and marked separately.

Acceptance: one real audio output and one end-to-end three-turn trajectory when available, with reproducible commands. If blocked, show exact failure and distinguish mock workflow from real inference. Stop/idle cloud resources when not actively needed.
```

## Prompt 5 — Minimal honest musical evaluation

```text
Implement a lightweight verifier with tempo estimate and absolute target error; document tolerance and possible half/double BPM ambiguity. Add chroma similarity only if straightforward, clearly labeled as pitch-class proxy, NOT melody verification. Optionally use monophonic pitch alignment if the source/output conditions justify it; do not overbuild. Silence, corrupt data, missing targets, unreliable estimates and unsupported attributes must return unknown/error/not_applicable, not pass. Instrumentation and mood remain manual/unknown unless a validated evaluator exists. Each metric records value, target, threshold, status, explanation and method version.

Use synthetic rhythmic/pitched fixtures for CPU tests: known tempos, altered tempos, identical/different chroma, silence, short/invalid input, different sample rates, missing target. Calibrate before evaluating pilot; report limits of estimates. Implement a summary per arm/turn separating new and carry-over constraints, overrides, known/unknown counts and descriptive rates; never count unknown as success. Do not use verifier-guided retries in main experiment. Run tests/lint and record actual results. Acceptance: deterministic evaluation report from test fixtures, honest metric names and coverage, no unsupported acoustic guarantees.
```

## Prompt 6 — Run the smallest useful matched pilot

```text
Read PROGRESS and actual remaining budget/time. Implement experiments/pilot.json with 1–3 original 15–30s compositions and 3 turns each. Use user-owned audio supplied by me, or clearly labeled synthetic fixtures if unavailable. Record licensing/provenance. Suggested trajectory: add strings and preserve original melody/known BPM, then make nostalgic, then add electronic percussion. Use only supported operations. Include explicit removal/override in CPU tests even if not in real pilot. Prepare an optional alternative trajectory for later research.

Run dry-run first: display 2 arms × 3 turns × number of sources, seed schedule, model settings, estimated runtime based on actual smoke, cost, artifact destinations and remaining budget. Start with ONE paired trajectory (6 edits) as minimum useful comparison. Expand up to THREE (18 edits) only if time/budget allow and within approved spend. Never regenerate selectively to make method look better. Match settings, previous-output policy and seed schedule. Save all generated outputs and failures, raw metrics and manifest. Full-history baseline is optional on one source if time permits; label latest-only comparator as weak, not evidence against full history. No claims of significance. Compare new vs carry-over compliance only where actually measured; unknown counts and denominators mandatory. Report descriptive observations and unexpected failures, including if method is worse. Save results/pilot_summary.md and machine-readable CSV/JSON. Do not invent entries for unrun experiments.

Acceptance: at least one complete paired trajectory if feasible; if only one arm works, document partial result and no comparative claim. Stop paid resources and verify shutdown when finished. Keep enough budget for any explicitly approved final demo run.
```

## Prompt 7 — Minimal demo, final testing and documentation

```text
If the core pipeline works and time remains, create a minimal Gradio app: audio upload/playback, instruction text or structured input, active constraint state, clarification messages, latest generated audio, metric results with unknown labels, reset/session isolation. Prefer displaying saved baseline/structured artifacts for demo instead of expensive live generation; clearly distinguish cached output, mock mode and real live generation. No public share link by default. Add basic file size/duration validation, safe temp paths, bounded concurrent generation and explicit real mode. If time is tight, skip UI and retain a reproducible CLI + audio demo.

Freeze features. Review code for maintainability, type annotations, naming, errors, secret leakage, dependency bloat, path safety, stale state, scientific confounds, hidden fallback and accidental cloud calls. Run full CPU pytest, ruff check, ruff format --check, CLI help, dry-run, and available opt-in real integration checks only within approved budget. Do not mark unrun tests passing. Fix substantive failures. Write README with motivation (musician + AI researcher), exact install/run commands, architecture, model/checkpoint revision, provider setup, example trajectory, actual results, evaluation limitations, baseline fairness, costs and future research. Include demo instructions and safe artifact links/paths. No fabricated numbers. Keep large/private files out of git; check licenses before publishing. Do not push or publish without approval.

Update PROGRESS with completed vs deferred scope, exact test counts and skipped tests, real vs mock outputs, costs (actual if verified, otherwise estimate), remaining blockers and provider shutdown status. Provide a concise final handoff: how to reproduce, where to find audio/results, what can truthfully be claimed in Eos, and next research steps. A usable MVP is the goal, not a paper. If only mock generation works, clearly call it an unvalidated scaffold.
```

## Prompt 8 — Independent final audit (optional, use buffer)

```text
Act as a skeptical senior ML engineer and research reviewer. Inspect actual files, git diff, run artifacts and test logs. Do not trust README claims without evidence. Check whether real audio exists and decodes, state retention is independent of acoustic compliance, prompt arms are fair, seed/settings match, all failures/unknowns are included, mock mode cannot leak into real results, and costs/resources are controlled. Find and fix critical correctness issues, run regression tests, then report pass/fail/blocked for each acceptance gate. No extra features. Identify the strongest honest Eos sentence supported by the actual implementation. Do not claim publication novelty or statistical superiority.
```

## Resume / emergency prompts

**Resume after context reset:**
```text
Read CLAUDE.md, PROMPTS.md, docs/PROGRESS.md, git status and latest run manifests. Determine the next unfinished phase based on actual evidence, not assumptions. Continue from there; do not repeat paid jobs or overwrite outputs. Recalculate remaining time and budget, and run relevant tests. Ask approval before new paid resources if not already authorized.
```

**If real inference is blocked:**
```text
Stop paid resources if idle. Diagnose the exact upstream error using pinned docs and logs. Time-box one minimal documented fallback (upstream CLI or service), with same source/task if feasible. If still blocked, finish CPU memory, prompt, workflow and evaluator tests; save exact commands for a future real run. Explicitly mark mock results and real inference unverified. Do not fabricate audio or claim working generation. Prioritize an honest Eos description over polish.
```

## Final acceptance checklist
- [ ] Real pretrained audio generation verified (not mock).
- [ ] At least one three-turn sequence from original audio; saved outputs and metadata.
- [ ] State persists constraints, handles override/removal/conflict, with unit tests.
- [ ] At least one matched latest-only vs structured comparison if feasible.
- [ ] Objective diagnostic and unknown/error handling tested, or clearly documented manual-only evaluation.
- [ ] CPU test suite and lint executed, results recorded; real tests separately identified.
- [ ] README reproducible; no secrets, unauthorized recordings or model weights committed.
- [ ] Cloud spending/shutdown verified or limitations disclosed.
- [ ] Eos wording reflects actually completed functionality, not hoped-for improvements.

## Application wording (only after real MVP)
“I've started building IntentFlow, a flow-matching music generation prototype extending my agent-memory research to preserving artistic intent across iterative edits.” This describes purpose, not validated efficacy. If the actual implementation is more limited, narrow the wording accordingly. If only design/mock exists, say “I'm exploring how structured creative memory could help music generation models retain artistic intent across edits.”
