# Pilot summary: pilot-v2

Backend: `ace-step/acestep-v15-turbo` | commit `28f22855f291c3073c07a090d16c96f5fba67f00` | source policy `previous_output_same_arm` | 1 candidate, no retries.

Descriptive only: tiny sample, no significance testing. Unknown is never counted as pass. Chroma is a pitch-class proxy, not melody verification. Instruments and mood were not automatically verified (manual listening required). Latest-only is a weak baseline; it is not evidence against full-history conversation memory.

`prompt coverage` = intended active constraints actually present in that arm's prompt (state retention in model input; NOT proof the audio obeys them). `new` / `intended carry-over` / `overridden` describe the user's cumulative intent, identical across arms.

| composition | arm | turn | prompt coverage | tempo (est/target) | tempo status | chroma vs original | new | intended carry-over | overridden |
|---|---|---|---|---|---|---|---|---|---|
| synthetic_a_minor_84 | latest_only | 1 | 3/3 | 83.35/84 | pass | 0.8335 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_a_minor_84 | latest_only | 2 | 1/4 | 80.75/84 | pass | 0.7545 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_a_minor_84 | latest_only | 3 | 1/5 | 60.09/84 | fail | 0.7436 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |
| synthetic_a_minor_84 | structured | 1 | 3/3 | 83.35/84 | pass | 0.8335 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_a_minor_84 | structured | 2 | 4/4 | 80.75/84 | pass | 0.7507 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_a_minor_84 | structured | 3 | 5/5 | 83.35/84 | pass | 0.6946 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |
| synthetic_d_major_120 | latest_only | 1 | 3/3 | 60.09/120 | unknown | 0.7564 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_d_major_120 | latest_only | 2 | 1/4 | 123.05/120 | pass | 0.5204 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_d_major_120 | latest_only | 3 | 1/5 | 184.57/120 | fail | 0.7438 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |
| synthetic_d_major_120 | structured | 1 | 3/3 | 60.09/120 | unknown | 0.7564 | instrument:strings;tempo_bpm;melody | - | - |
| synthetic_d_major_120 | structured | 2 | 4/4 | 123.05/120 | pass | 0.6117 | mood | instrument:strings;tempo_bpm;melody | - |
| synthetic_d_major_120 | structured | 3 | 5/5 | 117.45/120 | pass | 0.7777 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |

## Tempo check by arm (all turns with a tempo target)

- latest_only: 3 pass / 2 fail / 1 unknown-or-n/a (n=6)
- structured: 5 pass / 0 fail / 1 unknown-or-n/a (n=6)

## Failures / stopped trajectories

- none

## Prompts sent

- latest_only T1: `instrumental solo piano piece, with strings, 84 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 84 BPM.`
- latest_only T2: `instrumental solo piano piece, nostalgic mood. Requested change: Make it nostalgic.`
- latest_only T3: `instrumental solo piano piece, with electronic percussion. Requested change: Add electronic percussion.`
- structured T1: `instrumental solo piano piece, with strings, 84 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 84 BPM.`
- structured T2: `instrumental solo piano piece, with strings, 84 BPM, faithful to the original melody, nostalgic mood. Requested change: Make it nostalgic.`
- structured T3: `instrumental solo piano piece, with strings, electronic percussion, 84 BPM, faithful to the original melody, nostalgic mood. Requested change: Add electronic percussion.`
- latest_only T1: `instrumental solo piano piece, with strings, 120 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 120 BPM.`
- latest_only T2: `instrumental solo piano piece, nostalgic mood. Requested change: Make it nostalgic.`
- latest_only T3: `instrumental solo piano piece, with electronic percussion. Requested change: Add electronic percussion.`
- structured T1: `instrumental solo piano piece, with strings, 120 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 120 BPM.`
- structured T2: `instrumental solo piano piece, with strings, 120 BPM, faithful to the original melody, nostalgic mood. Requested change: Make it nostalgic.`
- structured T3: `instrumental solo piano piece, with strings, electronic percussion, 120 BPM, faithful to the original melody, nostalgic mood. Requested change: Add electronic percussion.`
