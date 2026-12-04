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


# Original 8-bar tune in A minor, 4/4 (bass alternates A2/E2).
MINOR_MELODY: tuple[tuple[int, float], ...] = (
    (69, 1.5), (72, 0.5), (71, 1), (69, 1),
    (67, 1), (69, 1), (64, 2),
    (65, 1), (67, 1), (69, 1), (72, 1),
    (71, 3), (64, 1),
    (69, 1.5), (72, 0.5), (76, 1), (74, 1),
    (72, 1), (71, 1), (69, 2),
    (67, 1), (65, 1), (64, 1), (71, 1),
    (69, 4),
)  # fmt: skip

# Original 8-bar tune in D major, 4/4 (bass alternates D3/A2).
MAJOR_MELODY: tuple[tuple[int, float], ...] = (
    (74, 0.5), (76, 0.5), (78, 1), (81, 1), (78, 1),
    (76, 1), (74, 1), (69, 2),
    (71, 1), (74, 1), (79, 1), (78, 1),
    (76, 4),
    (74, 0.5), (76, 0.5), (78, 1), (81, 1), (83, 1),
    (81, 1), (78, 1), (76, 2),
    (79, 1), (78, 1), (76, 1), (73, 1),
    (74, 4),
)  # fmt: skip

# name -> (notes, bpm, (bass root bar A, bass root bar B))
TUNES: dict[str, tuple[tuple[tuple[int, float], ...], float, tuple[int, int]]] = {
    "c_major_100": (DEMO_MELODY, 100.0, (48, 43)),
    "a_minor_84": (MINOR_MELODY, 84.0, (45, 40)),
    "d_major_120": (MAJOR_MELODY, 120.0, (50, 45)),
}


def render_tune(name: str, sr: int = SR) -> np.ndarray:
    """Render a registered original tune at its known tempo."""
    notes, bpm, roots = TUNES[name]
    return render_melody(notes, bpm=bpm, sr=sr, roots=roots)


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
    roots: tuple[int, int] = (48, 43),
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
            root = roots[(b // 4) % 2]  # alternate bass root per bar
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
