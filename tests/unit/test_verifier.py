"""Calibration tests for the verifier using synthetic fixtures with known ground truth."""

import numpy as np
import pytest

from intentflow.audio_fixtures import DEMO_MELODY, click_track, render_melody, write_wav
from intentflow.memory import apply_patch, new_state
from intentflow.planner import RuleParser
from intentflow.verifier import chroma_similarity, evaluate, tempo_check


@pytest.mark.parametrize("bpm", [80, 100, 120])
def test_tempo_passes_on_click_tracks(tmp_path, bpm):
    path = write_wav(tmp_path / "click.wav", click_track(bpm, 12))
    result = tempo_check(path, bpm)
    assert result.status == "pass", result.explanation
    assert abs(result.value - bpm) <= 5


def test_tempo_fails_on_clearly_different_tempo(tmp_path):
    path = write_wav(tmp_path / "click.wav", click_track(140, 12))
    assert tempo_check(path, 100).status == "fail"


def test_half_double_tempo_is_unknown_not_pass(tmp_path):
    path = write_wav(tmp_path / "click.wav", click_track(120, 12))
    result = tempo_check(path, 60)
    assert result.status == "unknown"
    assert "half/double" in result.explanation


def test_tempo_on_synthetic_melody(tmp_path):
    path = write_wav(tmp_path / "mel.wav", render_melody(bpm=100))
    result = tempo_check(path, 100)
    assert result.status in ("pass", "unknown")  # melody may read at half/double tempo
    assert result.status != "fail"


def test_tempo_not_applicable_without_target(tmp_path):
    path = write_wav(tmp_path / "click.wav", click_track(100, 6))
    assert tempo_check(path, None).status == "not_applicable"


def test_silence_is_unknown(tmp_path):
    path = write_wav(tmp_path / "silence.wav", np.zeros(44100 * 6, dtype=np.float32))
    assert tempo_check(path, 100).status == "unknown"
    assert chroma_similarity(path, path).status == "unknown"


def test_too_short_is_unknown(tmp_path):
    path = write_wav(tmp_path / "short.wav", click_track(100, 1))
    assert tempo_check(path, 100).status == "unknown"


def test_corrupt_file_is_error(tmp_path):
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"RIFF\x00\x00garbage")
    assert tempo_check(bad, 100).status == "error"
    assert chroma_similarity(bad, bad).status == "error"


def test_chroma_identical_high_transposed_lower(tmp_path):
    ref = write_wav(tmp_path / "ref.wav", render_melody(bpm=100))
    same = chroma_similarity(ref, ref)
    shifted_notes = tuple((p + 6, d) for p, d in DEMO_MELODY)
    tritone = write_wav(tmp_path / "tri.wav", render_melody(shifted_notes, bpm=100))
    other = chroma_similarity(tritone, ref)
    assert same.value > 0.99
    assert other.value < same.value - 0.2
    # Diagnostic: never a pass/fail verdict.
    assert same.status == "unknown" and same.diagnostic_only


def test_chroma_robust_to_tempo_change_via_dtw(tmp_path):
    ref = write_wav(tmp_path / "ref.wav", render_melody(bpm=100))
    slower = write_wav(tmp_path / "slow.wav", render_melody(bpm=84))
    assert chroma_similarity(slower, ref).value > 0.9


def test_chroma_handles_different_sample_rates(tmp_path):
    ref = write_wav(tmp_path / "ref.wav", render_melody(bpm=100))
    import librosa
    import soundfile as sf

    audio = librosa.resample(render_melody(bpm=100), orig_sr=44100, target_sr=16000)
    low = tmp_path / "low.wav"
    sf.write(str(low), audio, 16000)
    assert chroma_similarity(low, ref).value > 0.95


def test_evaluate_reports_manual_unknowns_for_instruments_and_mood(tmp_path):
    parser = RuleParser()
    state = new_state("s", "o", "h")
    for text in ["add strings, around 100 bpm", "make it nostalgic", "remove the strings"]:
        state = apply_patch(state, parser.parse(text)).state
    audio = write_wav(tmp_path / "a.wav", click_track(100, 8))
    results = {r.name: r for r in evaluate(audio, audio, state)}
    assert results["tempo_bpm"].status == "pass"
    assert results["mood"].status == "unknown"
    assert results["instrument:strings (absent)"].status == "unknown"
    assert results["chroma_similarity"].diagnostic_only


@pytest.mark.parametrize("name", ["c_major_100", "a_minor_84", "d_major_120"])
def test_registered_tunes_are_32_beats_and_read_at_known_tempo(tmp_path, name):
    from intentflow.audio_fixtures import SR, TUNES, render_tune

    notes, bpm, _ = TUNES[name]
    assert sum(d for _, d in notes) == 32
    audio = render_tune(name)
    assert 15 <= len(audio) / SR <= 30
    result = tempo_check(write_wav(tmp_path / f"{name}.wav", audio), bpm)
    assert result.status != "fail", result.explanation
