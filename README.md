# IntentFlow: Explicit Creative State for Multi-Turn Music Editing

**Does explicitly maintaining active creative constraints help a pretrained music model keep
earlier instructions across a sequence of edits?**

IntentFlow is a small research prototype (v0.1) for conversational music editing on top of the
pretrained flow-matching model [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5). A musician
starts from a short recording and asks for a sequence of edits ("add strings, keep my melody at
100 BPM" → "make it nostalgic" → "add electronic percussion"). Each edit is generated from the
previous output, and the question is whether earlier decisions survive later turns.

> **Scope.** A 10-hour MVP, not a paper. No model is trained, and the results are a small
> descriptive pilot with no significance testing. See [Limitations](#limitations).

## At a glance

- **Method:** an explicit, auditable creative state (constraints with locked/preference priority,
  provenance and history) is rendered into every prompt, and compared against a latest-request-only
  baseline and a full-history baseline under identical seeds, settings and source policy.
- **Pilot:** 39 real ACE-Step 1.5 edits, run locally on an Apple M5 with $0 cloud spend: 30 edits on
  three synthetic tunes and 9 on the author's own piano recording. Every run is reported.
- **Observation (preliminary):** the structured state reaches the model in full by construction
  (5/5 constraints at turn 3, against 1/5 for latest-only). On the one objective acoustic check, tempo
  stayed within ±5 BPM in 8/8 structured turns against 6/8 latest-only turns.

## Motivation

I'm a classical pianist, composer and music teacher as well as an ML researcher. Generative music
tools are good at producing *a* song but bad at helping musicians develop *their* song: each new
instruction tends to overwrite earlier creative decisions. IntentFlow applies agent-memory ideas
(explicit state, conflict detection, audit trails, verification with honest uncertainty) to that
problem.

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
                     turn record (prompt, seed, settings, hashes, timing, metrics): atomic JSON
```

**State semantics.**
- Constraints are `tempo_bpm` (40–220), `melody` (preserve original), `mood`, `key`, and one
  `instrument:<name>` per instrument, set to `include` or `exclude`.
- Omitted attributes carry over, and explicit updates supersede *preferences*.
- Changing a *locked* value requires unlocking it or explicit confirmation. Otherwise the turn
  returns a clarification and nothing is generated.
- Removing an instrument records an explicit absence constraint, so the instrument can't silently
  return.
- Invalid patches are atomic no-ops, and the input state is never mutated.

## Quickstart

Requires macOS on Apple Silicon (or Linux + CUDA), [uv](https://docs.astral.sh/uv/) and about 10 GB
of disk.

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -e ".[dev,ui]"
source .venv/bin/activate

python -m pytest -q          # CPU tests, no model needed
python -m intentflow.cli state "Add strings, keep the original melody at 100 BPM" \
    "Make it nostalgic" "Add electronic percussion" "remove the strings"   # state only, no audio
```

<details>
<summary><b>Install ACE-Step 1.5 for real generation</b></summary>

ACE-Step runs in its own pinned environment (gitignored):

```bash
git clone https://github.com/ace-step/ACE-Step-1.5 .upstream/ACE-Step-1.5
git -C .upstream/ACE-Step-1.5 checkout ca1e85fe9430179831e6bc6be790c332190a3866
(cd .upstream/ACE-Step-1.5 && uv sync --python 3.11)
```

Checkpoints (~9.4 GB) download from Hugging Face (`ACE-Step/Ace-Step1.5`) on the first real run.
Real generation never happens without `--real`. `--mock` is a labeled test fake that never produces
music and can't be mixed into a real session.

</details>

## Reproducing the pilot

```bash
python -m intentflow.cli smoke --real                      # one real generation
python -m intentflow.cli pilot                             # dry-run plan
python -m intentflow.cli pilot --real --max-edits 6        # matched multi-arm pilot
python -m intentflow.cli listening-sheet <run>             # blinded sheet for instrument/mood rating
python -m intentflow.cli export <run>                      # publish metadata with local paths removed
```

Pilot configurations are in `experiments/` (`pilot.json`, `pilot_v2.json`, `pilot_fullhistory.json`,
`pilot_3arm.json`).

<details>
<summary><b>Edit your own recording, run the UI, run the opt-in real test</b></summary>

```bash
python -m intentflow.cli edit --session results/sessions/me --create \
    --original path/to/my_recording.wav --request "add strings" --real
python -m intentflow.app                                   # local Gradio UI on 127.0.0.1
INTENTFLOW_REAL_TESTS=1 python -m pytest -q -m real
```

</details>

## Results

All numbers come from real ACE-Step 1.5 generations. Sanitized manifests, per-turn records
(prompts, seeds, settings, source/output hashes, timings, metrics) and CSVs are in `results/`.
Audio stays local (gitignored) and can be regenerated with the commands above.

**Setup.** Three synthetic originals (C major 100 BPM, A minor 84 BPM, D major 120 BPM; 17–24 s)
on the trajectory *add strings + keep melody at the known BPM → make it nostalgic → add electronic
percussion*. Each arm edits its own previous output, with matched seeds and settings, one candidate
and no retries: 30 real edits, 0 failures.

**1. Prompt coverage:** intended active constraints that reached the model.

| Turn | Latest-only | Structured | Full-history |
| :--- | :---: | :---: | :---: |
| 1 | 3/3 | 3/3 | 3/3 |
| 2 | 1/4 | 4/4 | 4/4 |
| 3 | 1/5 | 5/5 | 5/5 |

This holds by construction. It shows the constraint was kept and sent, not that the audio obeys it.

**2. Tempo within ±5 BPM of the turn-1 target** (turns 2–3, where the arms' prompts differ).

| Arm | Pass / fail | Notes |
| :--- | :---: | :--- |
| Latest-only | 6 / 2 (n=8) | Both fails at turn 3: 60.1 vs 84, 184.6 vs 120 |
| Structured | 8 / 0 (n=8) | |
| Full-history | 2 / 0 (n=2) | One composition only |

Read this as a preliminary observation, not a finding: three synthetic compositions, one seed
schedule, correlated turns. Chroma similarity to the original (diagnostic only) shows no consistent
difference between arms. Instruments and mood were not verified automatically. On this trajectory
structured and full-history prompts carry the same constraints (no removals or overrides), so the
pilot cannot separate structured state from full-history memory.

**3. Own recording (real piano).** The same three-arm trajectory on the first 30 s of the author's
piano recording (~108 BPM; audio not in the repo): 9/9 edits generated. Turn 1 passed in every arm
(112.4, shared output), and turn 2 failed in every arm (117.5). At turn 3, structured passed (107.7),
latest-only failed (152.0) and full-history failed (78.3). Tempo drifts more on the real recording,
and full-history failing where structured passed is a single data point. Artifacts:
`results/pilot-user-assign8/`.

**4. Reproducibility.** Identical requests are byte-identical within a worker process, and two
separate processes (`pilot-fullhistory`, `pilot-3arm`) reproduced each other byte for byte. The first
run after the checkpoint download (`pilot-v1`) is an outlier whose turn-1 output differs from every
later run with identical inputs (cause not diagnosed). Generation took about 66–119 s per 20 s edit
on the M5.

## Repository map

```
src/intentflow/
  schemas.py        frozen, validated types: CreativeState, Constraint, InstructionPatch, MetricResult
  memory.py         pure state transitions: add/update/remove, lock/unlock/release, clarification
  planner.py        deterministic rule parser over a fixed vocabulary + strict structured-JSON input
  prompting.py      one caption template, three arms: latest_only, structured, full_history
  generator.py      backend protocol, request/result types, test-only mock
  ace_backend.py    real ACE-Step adapter (talks to scripts/ace_worker.py in upstream's own env)
  verifier.py       tempo check with octave ambiguity, DTW chroma diagnostic, manual-only attributes
  workflow.py       transactional per-arm sessions with atomic persistence
  pilot.py          matched multi-arm pilot, CSV + markdown summary
  cli.py, app.py    command line and minimal local Gradio demo
experiments/        pilot configurations
examples/           the three synthetic original tunes
results/            sanitized run records (pilot-v1, pilot-v2, pilot-fullhistory, pilot-3arm, pilot-user-assign8)
docs/PROGRESS.md    decisions, evidence and next actions log
tests/              CPU tests (real-model test is opt-in)
```

## Limitations

- **Tiny pilot:** descriptive only, with no significance or superiority claims.
- **Synthetic originals:** the bundled tunes are additive tones, not human performances; a
  user-owned recording is the intended input.
- **Cover is approximate re-generation,** not lossless editing, so melody preservation is not
  guaranteed.
- **Proxies:** chroma similarity is a pitch-class proxy, not melody verification. Tempo estimates can
  be off by half or double; those cases are recorded as `unknown`, never as a pass.
- **Unverified attributes:** instruments and mood need listening.
- **State retention is not acoustic adherence:** absence prompts ("no strings") are requests, not
  guarantees.
- **Baselines:** latest-only is a weak baseline, and full-history ran on one composition. The real
  runs contain no removals or overrides, which are covered only by CPU tests.
- **Parser coverage:** the rule parser handles a fixed vocabulary, and unsupported phrasing returns
  a clarification.

## License

IntentFlow code is MIT-licensed. ACE-Step 1.5 code is MIT-licensed upstream. Model weights are
downloaded from Hugging Face under their own terms and are never committed here.
