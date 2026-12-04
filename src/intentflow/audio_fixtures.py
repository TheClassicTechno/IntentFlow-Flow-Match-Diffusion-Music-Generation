"""Synthetic audio for calibration tests and a clearly labeled synthetic original.

Nothing here is a human performance. The demo melody is a simple original diatonic
tune written for this project, rendered with additive piano-like tones at a known
tempo so tempo checks have ground truth.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100

# (MIDI pitch, duration in beats). Original 8-bar tune in C major, 4/4.
DEMO_MELODY: tuple[tuple[int, float], ...] = (
    (64, 1), (67, 1), (72, 1.5), (71, 0.5),
    (69, 1), (67, 1), (64, 2),
    (65, 1), (69, 1), (72, 1), (74, 1),
    (72, 1.5), (71, 0.5), (67, 2),
    (64, 1), (67, 1), (72, 1.5), (74, 0.5),
    (76, 1), (74, 1), (72, 2),
    (69, 1), (71, 1), (72, 1), (67, 1),
    (64, 1.5), (62, 0.5), (60, 2),
)  # fmt: skip


def midi_to_hz(pitch: float) -> float:
    return 440.0 * 2.0 ** ((pitch - 69) / 12)


def piano_tone(freq: float, seconds: float, sr: int = SR) -> np.ndarray:
    """Additive tone with fast attack and exponential decay (piano-like, not a piano)."""
    t = np.arange(int(seconds * sr)) / sr
    partials = sum((0.6**k) * np.sin(2 * np.pi * freq * (k + 1) * t) for k in range(5))
    envelope = np.minimum(1.0, t / 0.005) * np.exp(-3.0 * t)
    return (partials * envelope).astype(np.float32)


def render_melody(
    notes: tuple[tuple[int, float], ...] = DEMO_MELODY,
    bpm: float = 100.0,
    sr: int = SR,
    accompaniment: bool = True,
) -> np.ndarray:
    """Render ``notes`` at ``bpm``; optional root-note bass on every beat for a clear pulse."""
    beat = 60.0 / bpm
    total_beats = sum(d for _, d in notes)
    out = np.zeros(int((total_beats * beat + 1.0) * sr), dtype=np.float32)
    pos = 0.0
    for pitch, dur in notes:
        tone = piano_tone(midi_to_hz(pitch), dur * beat + 0.4, sr)
        start = int(pos * beat * sr)
        out[start : start + len(tone)] += tone[: len(out) - start]
        pos += dur
    if accompaniment:
        for b in range(int(total_beats)):
            root = 48 if (b // 4) % 2 == 0 else 43  # C3 / G2 alternating per bar
            tone = 0.5 * piano_tone(midi_to_hz(root), beat * 0.9, sr)
            start = int(b * beat * sr)
            out[start : start + len(tone)] += tone[: len(out) - start]
    return (0.8 * out / max(1e-9, float(np.max(np.abs(out))))).astype(np.float32)


def click_track(bpm: float, seconds: float, sr: int = SR) -> np.ndarray:
    """Short noise bursts on every beat: an unambiguous tempo fixture."""
    out = np.zeros(int(seconds * sr), dtype=np.float32)
    rng = np.random.default_rng(0)
    burst = rng.standard_normal(int(0.02 * sr)) * np.exp(-np.linspace(0, 8, int(0.02 * sr)))
    for start in np.arange(0, seconds, 60.0 / bpm):
        i = int(start * sr)
        out[i : i + len(burst)] += burst[: len(out) - i].astype(np.float32)
    return 0.8 * out / max(1e-9, float(np.max(np.abs(out))))


def write_wav(path: Path, audio: np.ndarray, sr: int = SR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), audio, sr, subtype="PCM_16")
    return path
