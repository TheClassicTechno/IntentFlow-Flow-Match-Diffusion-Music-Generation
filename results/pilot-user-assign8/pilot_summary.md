# Pilot summary: pilot-user-assign8

Backend: `ace-step/acestep-v15-turbo` | commit `0b9d5579efd74506486ea026de4236011f254fdb` | source policy `previous_output_same_arm` | 1 candidate, no retries.

Descriptive only: tiny sample, no significance testing. Unknown is never counted as pass. Chroma is a pitch-class proxy, not melody verification. Instruments and mood were not automatically verified (manual listening required). Latest-only is a weak baseline; it is not evidence against full-history conversation memory.

`prompt coverage` = intended active constraints actually present in that arm's prompt (state retention in model input; NOT proof the audio obeys them). `new` / `intended carry-over` / `overridden` describe the user's cumulative intent, identical across arms.

| composition | arm | turn | prompt coverage | tempo (est/target) | tempo status | chroma vs original | new | intended carry-over | overridden |
|---|---|---|---|---|---|---|---|---|---|
| user_assign8_30s | latest_only | 1 | 3/3 | 112.35/108 | pass | 0.8018 | instrument:strings;tempo_bpm;melody | - | - |
| user_assign8_30s | latest_only | 2 | 1/4 | 117.45/108 | fail | 0.629 | mood | instrument:strings;tempo_bpm;melody | - |
| user_assign8_30s | latest_only | 3 | 1/5 | 152.0/108 | fail | 0.7554 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |
| user_assign8_30s | structured | 1 | 3/3 | 112.35/108 | pass | 0.8018 | instrument:strings;tempo_bpm;melody | - | - |
| user_assign8_30s | structured | 2 | 4/4 | 117.45/108 | fail | 0.7327 | mood | instrument:strings;tempo_bpm;melody | - |
| user_assign8_30s | structured | 3 | 5/5 | 107.67/108 | pass | 0.7043 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |
| user_assign8_30s | full_history | 1 | 3/3 | 112.35/108 | pass | 0.8018 | instrument:strings;tempo_bpm;melody | - | - |
| user_assign8_30s | full_history | 2 | 4/4 | 117.45/108 | fail | 0.799 | mood | instrument:strings;tempo_bpm;melody | - |
| user_assign8_30s | full_history | 3 | 5/5 | 78.3/108 | fail | 0.7501 | instrument:electronic percussion | instrument:strings;tempo_bpm;melody;mood | - |

## Tempo check by arm (all turns with a tempo target)

- latest_only: 1 pass / 2 fail / 0 unknown-or-n/a (n=3)
- structured: 2 pass / 1 fail / 0 unknown-or-n/a (n=3)
- full_history: 1 pass / 2 fail / 0 unknown-or-n/a (n=3)

## Failures / stopped trajectories

- none

## Prompts sent

- latest_only T1: `instrumental solo piano piece, with strings, 108 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 108 BPM.`
- latest_only T2: `instrumental solo piano piece, nostalgic mood. Requested change: Make it nostalgic.`
- latest_only T3: `instrumental solo piano piece, with electronic percussion. Requested change: Add electronic percussion.`
- structured T1: `instrumental solo piano piece, with strings, 108 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 108 BPM.`
- structured T2: `instrumental solo piano piece, with strings, 108 BPM, faithful to the original melody, nostalgic mood. Requested change: Make it nostalgic.`
- structured T3: `instrumental solo piano piece, with strings, electronic percussion, 108 BPM, faithful to the original melody, nostalgic mood. Requested change: Add electronic percussion.`
- full_history T1: `instrumental solo piano piece, with strings, 108 BPM, faithful to the original melody. Requested change: Add strings, keep the original melody at 108 BPM.`
- full_history T2: `instrumental solo piano piece, with strings, 108 BPM, faithful to the original melody, nostalgic mood. Requested change: Add strings, keep the original melody at 108 BPM; Make it nostalgic.`
- full_history T3: `instrumental solo piano piece, with strings, electronic percussion, 108 BPM, faithful to the original melody, nostalgic mood. Requested change: Add strings, keep the original melody at 108 BPM; Make it nostalgic; Add electronic percussion.`
