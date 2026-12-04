# IntentFlow

**Does explicitly maintaining active creative constraints help a pretrained music model retain
earlier instructions across sequential edits?**

IntentFlow is a small research prototype (v0.1) for iterative, conversational music editing on top
of a pretrained flow-matching music model, [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5).
A musician starts from their own short recording and asks for a sequence of edits ("add strings,
keep my melody at 100 BPM" → "make it nostalgic" → "add electronic percussion"). Each edit is
generated from the previous output. The question is whether earlier decisions survive later turns.

IntentFlow keeps an explicit, auditable **creative state** — active constraints with
locked/preference priority, provenance and history — and renders it into every prompt. A matched
pilot compares this against a latest-request-only baseline under identical seeds, settings and
source policy.

> This is a 10-hour MVP, not a paper. No model is trained; results are a tiny descriptive pilot.
> See [Limitations](#limitations).

## Motivation

I'm a classical pianist, composer and music teacher as well as an ML researcher (audio ML,
generative modeling, and multi-turn agent memory/verification). Generative music tools are good at
producing *a* song, but bad at helping musicians develop *their* song: each new instruction tends to
overwrite earlier creative decisions. IntentFlow applies agent-memory ideas — explicit state,
conflict detection, audit trails, verification with honest uncertainty — to that problem.

## How it works

```
request text ──► planner (rule parser / structured JSON) ──► InstructionPatch
                                                              │
CreativeState (immutable, versioned) ◄── memory.apply_patch ◄─┘   lock conflicts / ambiguity
        │                                                          → clarification, no generation
        ▼
prompting.render(arm) ──► caption ──► ACE-Step 1.5 cover (src = previous output of same arm)
                                              │
                                              ▼
                       verifier: tempo check (objective), chroma (diagnostic), manual unknowns
                                              │
                                              ▼
                     turn record (prompt, seed, settings, hashes, timing, metrics) — atomic JSON
```

| Module | Role |
|---|---|
| `schemas.py` | Frozen, validated types: `CreativeState`, `Constraint`, `InstructionPatch`, `MetricResult` |
| `memory.py` | Pure state transitions: add/update/remove, lock/unlock/release, no-op, clarification |
| `planner.py` | Deterministic rule parser over a fixed vocabulary + strict structured-JSON input |
| `prompting.py` | One caption template, three arms: `latest_only`, `structured`, `full_history` |
| `generator.py` | Backend protocol, request/result types, **test-only** mock |
| `ace_backend.py` + `scripts/ace_worker.py` | Real ACE-Step adapter (persistent worker in upstream's own env) |
| `verifier.py` | Tempo check w/ octave ambiguity, DTW chroma diagnostic, manual-only attributes |
| `workflow.py` | Transactional per-arm sessions with atomic persistence |
| `pilot.py` | Matched multi-arm pilot, CSV + markdown summary |
| `cli.py` / `app.py` | CLI and minimal local Gradio demo |

### State semantics

* Constraints: `tempo_bpm` (40–220), `melody` (preserve original), `mood`, `key`, and one
  `instrument:<name>` key per instrument with value `include`/`exclude`.
* Omitted attributes carry over. Explicit updates supersede *preferences*. Changing a *locked* value
  requires unlocking or explicit confirmation; otherwise the turn returns a clarification and nothing
  is generated. Removing an instrument records an explicit absence constraint so it can't silently
  return. Invalid patches are atomic no-ops. Input state is never mutated.

## Install

Requires macOS on Apple Silicon (or Linux + CUDA), [uv](https://docs.astral.sh/uv/), ~10 GB disk.

```bash
# IntentFlow itself (CPU-only dev env: numpy, soundfile, librosa)
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -e ".[dev,ui]"

# Pinned upstream ACE-Step 1.5 in its own environment (gitignored)
git clone https://github.com/ace-step/ACE-Step-1.5 .upstream/ACE-Step-1.5
git -C .upstream/ACE-Step-1.5 checkout ca1e85fe9430179831e6bc6be790c332190a3866
(cd .upstream/ACE-Step-1.5 && uv sync --python 3.11)
# Checkpoints (~9.4 GB) auto-download from HuggingFace ACE-Step/Ace-Step1.5 on first real run.
```

## Run

```bash
source .venv/bin/activate
python -m pytest -q && ruff check . && ruff format --check .     # CPU tests, no model

python -m intentflow.cli state "Add strings, keep the original melody at 100 BPM" \
    "Make it nostalgic" "Add electronic percussion" "remove the strings"   # state only

python -m intentflow.cli smoke --real                                   # one real generation
python -m intentflow.cli pilot                                          # dry-run plan
python -m intentflow.cli pilot --real --max-edits 6                     # matched pilot
python -m intentflow.cli edit --session results/sessions/me --create \
    --original path/to/my_recording.wav --request "add strings" --real  # your own session
python -m intentflow.app                                                # local UI, 127.0.0.1
INTENTFLOW_REAL_TESTS=1 python -m pytest -q -m real                     # opt-in real test
```

Real generation never happens without `--real`; `--mock` is a labeled test fake that never produces
music and can't be mixed into a real session.

## Results

_Pending real pilot run — see `docs/PROGRESS.md`._

## Limitations

* **Tiny pilot**: descriptive only; no significance or superiority claims.
* **Synthetic original**: the bundled original is a synthetic tune (additive tones), not a human
  performance; a user-owned recording is the intended input.
* **Cover is approximate re-generation**, not lossless editing; melody preservation is not guaranteed.
* **Chroma similarity** is a pitch-class proxy (loses octave and ordering beyond DTW alignment), not
  melody verification. **Tempo** estimates can be off by half/double; such cases are `unknown`.
* **Instruments and mood are not automatically verified**; they require listening.
* **State retention ≠ acoustic adherence**: the state proves the constraint was *kept and sent*, not
  that the model obeyed it. Absence prompts ("no strings") are requests, not guarantees.
* **Latest-only is a weak baseline**; a full-history arm is implemented but not run unless reported.
* The rule parser handles a fixed vocabulary; unsupported phrasing returns a clarification.

## Licenses

IntentFlow code: MIT. ACE-Step 1.5 code is MIT-licensed upstream; model weights are downloaded from
HuggingFace under their own terms and are never committed here.
