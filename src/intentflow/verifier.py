"""Lightweight, explicitly uncertain audio checks.

* ``tempo_check``  - objective check: estimated BPM vs target with a tolerance. If only
  a half/double-tempo reading matches, the status is ``unknown`` (octave ambiguity),
  never ``pass``.
* ``chroma_similarity`` - DIAGNOSTIC ONLY: DTW-aligned pitch-class (chroma) cosine
  similarity to the original. It ignores octave and timbre and is NOT proof of melody
  preservation, so it never yields pass/fail.
* Instruments and mood have no validated evaluator here: they are reported as
  ``unknown`` and require listening.

Silence, very short or undecodable audio yields ``unknown``/``error``, never ``pass``.
"""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np

from .schemas import EXCLUDE, INSTRUMENT_PREFIX, CreativeState, MetricResult

ANALYSIS_SR = 22050
MIN_SECONDS = 3.0
SILENCE_RMS = 1e-3
DEFAULT_TEMPO_TOLERANCE = 5.0

TEMPO_METHOD = "tempo/librosa-beat_track/1"
CHROMA_METHOD = "chroma/cqt-dtw-cosine/1"
MANUAL_METHOD = "manual/1"


def load_mono(path: Path) -> np.ndarray:
    """Decode ``path`` to mono float32 at ANALYSIS_SR; raise ValueError if it cannot."""
    try:
        audio, _ = librosa.load(str(path), sr=ANALYSIS_SR, mono=True)
    except Exception as exc:  # audioread/soundfile raise heterogeneous errors
        raise ValueError(f"cannot decode {path}: {exc}") from exc
    return audio.astype(np.float32)


def _usable(audio: np.ndarray) -> str | None:
    """Return a reason the audio cannot be analysed, or None if it can."""
    if len(audio) < MIN_SECONDS * ANALYSIS_SR:
        return f"audio shorter than {MIN_SECONDS:.0f}s"
    if float(np.sqrt(np.mean(audio**2))) < SILENCE_RMS:
        return "audio is (near) silent"
    return None


def estimate_tempo(audio: np.ndarray) -> float:
    """Global tempo estimate in BPM from librosa's beat tracker."""
    tempo, _ = librosa.beat.beat_track(y=audio, sr=ANALYSIS_SR)
    return float(np.atleast_1d(tempo)[0])


def tempo_check(
    path: Path, target_bpm: float | None, tolerance: float = DEFAULT_TEMPO_TOLERANCE
) -> MetricResult:
    """Compare the estimated tempo of ``path`` with ``target_bpm``."""
    base = {"name": "tempo_bpm", "target": target_bpm, "threshold": tolerance,
            "method_version": TEMPO_METHOD}  # fmt: skip
    if target_bpm is None:
        return MetricResult(
            status="not_applicable", explanation="no active tempo constraint", **base
        )
    try:
        audio = load_mono(path)
    except ValueError as exc:
        return MetricResult(status="error", explanation=str(exc), **base)
    reason = _usable(audio)
    if reason:
        return MetricResult(status="unknown", explanation=reason, **base)

    estimate = estimate_tempo(audio)
    direct = abs(estimate - target_bpm)
    octave = min(abs(estimate * 2 - target_bpm), abs(estimate / 2 - target_bpm))
    details = {"direct_error": round(direct, 2), "octave_error": round(octave, 2)}
    if direct <= tolerance:
        status, why = "pass", f"estimate {estimate:.1f} within ±{tolerance} of {target_bpm}"
    elif octave <= tolerance:
        status = "unknown"
        why = f"estimate {estimate:.1f} matches target only at half/double tempo (ambiguous)"
    else:
        status, why = "fail", f"estimate {estimate:.1f} differs from {target_bpm} by {direct:.1f}"
    return MetricResult(value=round(estimate, 2), status=status, explanation=why,
                        details=details, **base)  # fmt: skip


def chroma_similarity(path: Path, reference: Path) -> MetricResult:
    """DTW-aligned mean chroma cosine similarity in [0, 1]. Diagnostic only."""
    base = {"name": "chroma_similarity", "method_version": CHROMA_METHOD, "diagnostic_only": True}
    try:
        cand, ref = load_mono(path), load_mono(reference)
    except ValueError as exc:
        return MetricResult(status="error", explanation=str(exc), **base)
    for label, audio in (("candidate", cand), ("reference", ref)):
        reason = _usable(audio)
        if reason:
            return MetricResult(status="unknown", explanation=f"{label}: {reason}", **base)

    hop = 2048
    c1 = librosa.feature.chroma_cqt(y=cand, sr=ANALYSIS_SR, hop_length=hop)
    c2 = librosa.feature.chroma_cqt(y=ref, sr=ANALYSIS_SR, hop_length=hop)
    _, path_idx = librosa.sequence.dtw(X=c1, Y=c2, metric="cosine")
    a = c1[:, path_idx[:, 0]]
    b = c2[:, path_idx[:, 1]]
    cos = np.sum(a * b, axis=0) / (np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0) + 1e-9)
    value = float(np.mean(cos))
    return MetricResult(
        status="unknown",  # a proxy score, not a verified pass/fail judgement
        value=round(value, 4),
        explanation="pitch-class similarity after DTW alignment; NOT melody verification",
        **base,
    )


def manual_check(key: str, value: object) -> MetricResult:
    """Placeholder result for attributes that need human listening."""
    return MetricResult(
        name=key,
        status="unknown",
        explanation=f"requires listening: no validated automatic evaluator for {key}={value!r}",
        method_version=MANUAL_METHOD,
    )


def evaluate(audio_path: Path, original_path: Path, intended: CreativeState) -> list[MetricResult]:
    """Check one output against the *intended* cumulative constraints (same for all arms)."""
    active = intended.active()
    tempo = active.get("tempo_bpm")
    results = [tempo_check(audio_path, tempo.value if tempo else None)]
    results.append(chroma_similarity(audio_path, original_path))
    for key, constraint in active.items():
        if key.startswith(INSTRUMENT_PREFIX) or key in ("mood", "key"):
            label = key
            if key.startswith(INSTRUMENT_PREFIX) and constraint.value == EXCLUDE:
                label = f"{key} (absent)"
            results.append(manual_check(label, constraint.value))
    return results
