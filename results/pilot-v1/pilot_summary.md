# Pilot summary: pilot-v1

Backend: `ace-step/acestep-v15-turbo` | commit `b26925de571c049226190c6ee4be1a5601cb01b7` | source policy `previous_output_same_arm` | 1 candidate, no retries.

Descriptive only: tiny sample, no significance testing. Unknown is never counted as pass. Chroma is a pitch-class proxy, not melody verification. Instruments and mood were not automatically verified (manual listening required). Latest-only is a weak baseline; it is not evidence against full-history conversation memory.

`prompt coverage` = intended active constraints actually present in that arm's prompt (state retention in model input; NOT proof the audio obeys them). `new` / `intended carry-over` / `overridden` describe the user's cumulative intent, identical across arms.

| composition | arm | turn | prompt coverage | tempo (est/target) | tempo status | chroma vs original | new | intended carry-over | overridden |
|---|---|---|---|---|---|---|---|---|---|
| synthetic_melody_100bpm | latest_only | 1 | 3/3 | 184.57/100 | fail | 0.6929 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_melody_100bpm | latest_only | 2 | 1/4 | 99.38/100 | pass | 0.5626 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_melody_100bpm | latest_only | 3 | 1/5 | 99.38/100 | pass | 0.659 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |
| synthetic_melody_100bpm | structured | 1 | 3/3 | 184.57/100 | fail | 0.6929 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_melody_100bpm | structured | 2 | 4/4 | 99.38/100 | pass | 0.6497 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_melody_100bpm | structured | 3 | 5/5 | 99.38/100 | pass | 0.7356 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |

## Tempo check by arm (all turns with a tempo target)

- latest_only: 2 pass / 1 fail / 0 unknown-or-n/a (n=3)
- structured: 2 pass / 1 fail / 0 unknown-or-n/a (n=3)

## Failures / stopped trajectories

- none

## Prompts sent

- latest_only T1: `instrumental solo piano piece, with strings, 100 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 100 BPM.`
- latest_only T2: `instrumental solo piano piece, nostalgic mood. Requested change: Make it nostalgic.`
- latest_only T3: `instrumental solo piano piece, with electronic percussion. Requested change: Add electronic percussion.`
- structured T1: `instrumental solo piano piece, with strings, 100 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 100 BPM.`
- structured T2: `instrumental solo piano piece, with strings, 100 BPM, faithful to the original melody, nostalgic mood. Requested change: Make it nostalgic.`
- structured T3: `instrumental solo piano piece, with strings, electronic percussion, 100 BPM, faithful to the original melody, nostalgic mood. Requested change: Add electronic percussion.`
