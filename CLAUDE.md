# IntentFlow — project instructions for Claude Code

## Mission and constraints
Build a real, small AI music editing prototype in **10 focused development hours**, with a target of $10–20 and a hard ceiling of $30 in cloud compute. This is for the Eos Fellowship application (December 15, 2026), not a finished research paper. The developer is a Stanford CS AI BS/MS student, classical pianist, composer and music teacher with prior audio ML, generative modeling and multi-turn agent memory/verification research (MACS). The motivating idea is to help musicians develop their own music while maintaining control over earlier creative decisions. Never present preliminary observations as established findings or claim a novel foundation model.

**Core question:** Does explicitly maintaining active creative constraints help a pretrained music model retain earlier instructions across sequential edits? The hypothesis may be false. Preserve negative results.

## Scope and definition of done
- P0: real pretrained ACE-Step 1.5 audio-to-audio generation from an original 15–30 second recording; one complete three-turn editing trajectory; persistent structured creative state with add/update/remove; audio outputs and reproducible metadata; a clear README.
- P1: matched comparison of latest-only prompts and structured-state prompts, up to three compositions × three edits × two arms = 18 generated edits; one or two honest audio checks; minimal Gradio UI with original/latest audio, editing request, active memory, and metric status.
- P2 only if time remains: full-history comparator on one composition, optional demo recording, informal musician feedback with consent.
- Out of scope: training, LoRA, RL/GRPO, multi-agent orchestration, RAG, vector databases, accounts, deployment infrastructure, full DAW, large benchmark, formal user study or paper. Do not introduce them without explicit approval.

## First read / sources of truth
- Read `PROMPTS.md` for phased execution; inspect repository before modifying files.
- ACE-Step repo: https://github.com/ace-step/ACE-Step-1.5
- Python inference: https://ace-step.github.io/ACE-Step-1.5/en/INFERENCE
- REST API: https://github.com/ace-step/ACE-Step-1.5/blob/main/docs/en/API.md
- Pricing: https://modal.com/pricing and the user's VESSL dashboard (actual account rates/availability govern).
- Pin an upstream release or commit and record model/checkpoint, dependency lock, GPU and exact command. Inspect that revision's docs/code before implementing; do not invent API names. Python and REST parameter names differ. Cover/repaint require source audio; their duration follows source audio in recent revisions. Treat cover as approximate re-generation, not lossless editing. Use documented instrumental settings; verify them. Prefer one supported backend/task (`cover`) throughout pilot. Choose a supported fast checkpoint and inference settings after smoke test. Do not assume exact melody preservation or that a reference-audio style input is the edit source.

## Architecture and repository layout
Keep core logic independent of cloud/model/UI. Use Python 3.11 for local code if compatible; isolate upstream runtime if needed. Prefer standard library dataclasses or Pydantic, pathlib, pytest, ruff, numpy, soundfile and librosa; Gradio optional. Avoid heavyweight dependencies in CPU-only tests.

```text
CLAUDE.md
PROMPTS.md
README.md
pyproject.toml
.env.example
.gitignore
src/intentflow/
  __init__.py
  schemas.py          # validated domain types
  memory.py           # pure state transitions
  planner.py          # parser protocol, simple fallback, optional LLM adapter
  prompting.py        # latest-only / full-history / structured renderers
  generator.py        # backend protocol, requests/results, mock
  ace_backend.py      # real adapter, lazy imports/network boundary
  verifier.py         # audio checks, explicit uncertainty
  workflow.py         # session orchestration, per-arm artifact persistence
  cli.py              # smoke, edit, pilot commands
  app.py              # optional Gradio
experiments/pilot.json
scripts/               # only necessary provider setup / smoke commands
examples/              # user-owned recordings or documented synthetic originals
results/               # local raw outputs, manifests, CSV; large files gitignored
tests/               
  unit/
  integration/
  fixtures/
docs/PROGRESS.md
```
A smaller equivalent layout is acceptable. Do not create empty modules just to match the tree. Use editable install and `python -m intentflow.cli` or equivalent documented CLI.

## Domain model and state semantics
Use typed `CreativeState`, `InstructionPatch`, `GenerationRequest`, `GenerationResult`, `MetricResult`, and `TurnRecord` (names may vary). State includes original audio ID/hash, turn index, constraints keyed by attribute, status, target value, priority (locked vs preference), provenance (turn), and audit history. MVP attributes: tempo BPM, melody preservation, instruments, mood; optional key. Treat original audio as immutable; distinguish original reference from previous generated source. Store session state independently per user/experiment arm. Serialize versioned JSON. Never mutate input state in place.

Patch operations: set/update, add/remove instrument, unlock/release, no-op, clarification. Omitted attributes remain active. Explicit updates supersede previous flexible values; explicit release deactivates a constraint; removing strings must remove it from the active desired set and optionally add an explicit absence constraint. Ambiguous or conflicting instructions to locked attributes require clarification and no generation. No-op must not erase state. Validate BPM range (document choice, e.g. 40–220), normalize duplicates/case, restrict allowed fields, reject malformed output. Do not let LLM output execute code, choose paths or control spending. Provide deterministic structured input or simple parser fallback; LLM parsing optional, temperature low if supported, JSON validated; never send recordings to text LLM. Display what changed and what remains active. Render positive/negative requirements consistently; absence prompts are requests, not guaranteed behavior.

Example trajectory (all instrumental): turn 1 add strings and keep original melody and 100 BPM; turn 2 make nostalgic; turn 3 add electronic percussion. Also test explicit removal and tempo override in CPU tests. A user-owned melody may actually be at another tempo; use its known tempo instead of arbitrarily claiming 100 BPM.

## Generation, fairness and reproducibility
- Backend protocol accepts validated request with caption, source path, seed and supported generation configuration; returns actual audio path, status, timing and model metadata. A mock is for tests only, visibly labeled and never counted as real output.
- Baseline latest-only receives latest request and same type of source as intervention. Structured arm receives latest request plus active constraints. Optional full-history comparator receives all prior user messages, same parser-independent setup. Do not claim structured memory beats standard conversation memory without testing that baseline.
- Use previous output from the same arm as next source, with same original on turn 1; this measures cumulative trajectory performance. Record that sources diverge naturally; optionally add same-source replay for a controlled comparison. If using original as source at every turn instead, clearly label as repeated re-generation, not sequential editing. Never silently switch source policies between arms.
- Match model revision, generation mode, seed schedule, output duration, steps, cover settings, number of candidates and retry policy across arms. No verifier-driven retries in main pilot (confounds compute); optional separately labeled demo only. Save actual seeds/parameters, source hash, output hash, elapsed time, status/error and prompts. No cherry-picking or overwriting outputs. Use unique run directories and atomic metadata writes. Failed generation does not silently advance the audio chain; record failure and stop affected trajectory or document retry.

## Verification and research honesty
- At minimum implement one objective check and one diagnostic if practical: estimated tempo error (report BPM, target, tolerance e.g. ±5 BPM, half/double-tempo ambiguity) and chroma similarity with alignment if needed. Chroma is pitch-class similarity, NOT proof of melody preservation. Optionally use monophonic F0/MIDI note alignment only when appropriate; polyphonic transcription is unreliable. Silence/short/corrupt data yields unknown/error, never automatic pass.
- `MetricResult` contains metric name, value, target/threshold, status (`pass`, `fail`, `unknown`, `not_applicable`, `error`), explanation and method version. Unvalidated proxies should be reported as diagnostic scores, not as verified compliance. Instrument/mood checks default to manual/unknown; don't equate prompt content with actual audio. Include per-turn new vs carry-over vs overridden constraints and coverage/denominators in summary. Do not count unknown as pass. Report small pilot descriptively, no significance or superiority claims.
- Calibrate checks with generated synthetic tones/beat fixtures, known changes, silence and corrupt audio; use held-out or clearly labeled calibration examples. Document limitations, including tempo octave ambiguity and pitch class ordering loss. No fabricated metrics/audio, hidden mock fallback or invented user feedback.

## Cloud and security
Default to CPU development and mocked tests. Prefer VESSL if credits are redeemed and environment ready; use Modal only if setup is faster. One GPU (L40S 48GB preferred if available; supported equivalent acceptable). No automatic provisioning or paid runs until user approves provider, actual rate and spending cap. Require explicit `--real` for real generation and `--max-edits` for batch jobs; dry-run prints plan/cost assumptions. Target <=5–8 billed GPU hours, stop earlier as needed to stay below $30 including ancillary charges. Use a $20 soft threshold; reserve room for storage/CPU/download/API charges. Log elapsed billed-session estimates; cloud dashboard is authoritative. Set provider timeout/idle shutdown, clean up only resources created for this run, verify shutdown, preserve artifacts. Never run both providers concurrently. No secrets in code, logs, prompts, repo or README; env vars only. No public server/share link by default. Validate uploaded file size/type/duration, use safe generated filenames, isolate sessions, avoid arbitrary shell execution. Only use user-owned/authorized audio; no private recordings in public repo without consent. Check upstream license and checkpoint terms before redistribution; never commit weights.

## Engineering standards
- Readable, idiomatic code, small functions, meaningful names, type annotations on public interfaces, docstrings for public APIs, comments explaining nonobvious decisions. No giant notebook or single monolithic app. Keep configuration separate from logic; avoid hardcoded absolute paths, GPU IDs, API credentials, model-specific constants outside adapter.
- Pure functions for state/prompt logic; dependency injection for generator/parser; lazy model import; bounded timeouts and retries; explicit errors with actionable messages; deterministic seed configuration; structured logs. Don't catch and ignore all exceptions. No unnecessary abstractions, duplicated code, unused dependencies or TODO placeholders masquerading as completed features.
- Keep original files safe; inspect git status; do not overwrite unrelated changes, commit/push or publish without permission. Do not install globally or execute destructive commands.
- Test behavior, not implementation details. Use pytest tmp_path, synthetic fixtures, fake generator and mocked network. CPU tests must run without credentials, GPU, model download or paid APIs. Mark real integration tests opt-in and skip explicitly if unavailable. Test negative paths and session isolation. Run `python -m pytest -q`, `ruff check .`, `ruff format --check .` (or documented equivalent); fix actual failures, don't weaken assertions. No claim tests passed unless executed. Record exact results in docs/PROGRESS.md.

## Progress and time gates
Maintain `docs/PROGRESS.md`: completed work, commands/results, actual blockers, decisions, remaining time/budget, artifacts and next action. Read it when resuming. At 90 min without working real inference, stop expensive debugging; diagnose once, use documented upstream CLI/UI or CPU workflow fallback, report blocker. At hour 6, cut polish if necessary. At hour 8, freeze features and document. If no real audio is generated, explicitly call it an unvalidated scaffold, not a working music prototype. The 10-hour target is a planning constraint, not a guaranteed runtime.

## Final acceptance and application wording
A real MVP requires at least one original + three valid generated edits, state audit trail showing earlier requirements survive as state, saved prompts/settings/audio, passing CPU tests and reproducible run instructions. A baseline comparison and honest metric summary are strongly preferred. A UI is optional if CLI and demo artifacts work. Distinguish state retention from actual acoustic adherence. Report completed versus deferred work, cost, model limitations and all failed/skipped tests. For Eos, only after implementing real functionality: “I've started building IntentFlow, a flow-matching music generation prototype extending my agent-memory research to preserving artistic intent across iterative edits.” If only scaffold/mock exists, say “I'm exploring a design for...” instead. No claim of actual improvements without evidence.
