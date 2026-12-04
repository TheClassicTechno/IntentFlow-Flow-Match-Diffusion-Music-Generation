# Pilot summary: pilot-fullhistory

Backend: `ace-step/acestep-v15-turbo` | commit `28f22855f291c3073c07a090d16c96f5fba67f00` | source policy `previous_output_same_arm` | 1 candidate, no retries.

Descriptive only: tiny sample, no significance testing. Unknown is never counted as pass. Chroma is a pitch-class proxy, not melody verification. Instruments and mood were not automatically verified (manual listening required). Latest-only is a weak baseline; it is not evidence against full-history conversation memory.

`prompt coverage` = intended active constraints actually present in that arm's prompt (state retention in model input; NOT proof the audio obeys them). `new` / `intended carry-over` / `overridden` describe the user's cumulative intent, identical across arms.

| composition | arm | turn | prompt coverage | tempo (est/target) | tempo status | chroma vs original | new | intended carry-over | overridden |
|---|---|---|---|---|---|---|---|---|---|
| synthetic_melody_100bpm | full_history | 1 | 3/3 | 99.38/100 | pass | 0.6954 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_melody_100bpm | full_history | 2 | 4/4 | 99.38/100 | pass | 0.6222 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_melody_100bpm | full_history | 3 | 5/5 | 99.38/100 | pass | 0.7553 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |

## Tempo check by arm (all turns with a tempo target)

- full_history: 3 pass / 0 fail / 0 unknown-or-n/a (n=3)

## Failures / stopped trajectories

- none

## Prompts sent

- full_history T1: `instrumental solo piano piece, with strings, 100 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 100 BPM.`
- full_history T2: `instrumental solo piano piece, with strings, 100 BPM, faithful to the original melody, nostalgic mood. Requested change: Add strings, keep the original melody at 100 BPM; Make it nostalgic.`
- full_history T3: `instrumental solo piano piece, with strings, electronic percussion, 100 BPM, faithful to the original melody, nostalgic mood. Requested change: Add strings, keep the original melody at 100 BPM; Make it nostalgic; Add electronic percussion.`
