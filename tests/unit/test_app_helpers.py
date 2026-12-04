"""Tests for the UI's pure helpers (no gradio needed)."""

import numpy as np
import pytest

from intentflow import app
from intentflow.audio_fixtures import render_melody, write_wav


def test_validate_upload_copies_to_safe_name(tmp_path):
    src = write_wav(tmp_path / "my song (final).wav", render_melody(bpm=100)[: 44100 * 8])
    out = app.validate_upload(src, tmp_path / "dest")
    assert out.parent == tmp_path / "dest" and out.name.startswith("original_")
    assert " " not in out.name and out.is_file()


@pytest.mark.parametrize(
    ("name", "seconds", "match"),
    [("a.txt", 8, "unsupported"), ("short.wav", 2, "duration"), ("long.wav", 70, "duration")],
)
def test_validate_upload_rejects(tmp_path, name, seconds, match):
    path = tmp_path / name
    if name.endswith(".wav"):
        write_wav(path, np.full(int(44100 * seconds), 0.1, dtype=np.float32))
    else:
        path.write_text("hello")
    with pytest.raises(app.UploadError, match=match):
        app.validate_upload(path, tmp_path / "dest")


def test_corrupt_upload_rejected(tmp_path):
    path = tmp_path / "bad.wav"
    path.write_bytes(b"RIFFnope")
    with pytest.raises(app.UploadError, match="decode"):
        app.validate_upload(path, tmp_path / "dest")


def test_mock_session_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "SESSIONS_DIR", tmp_path / "sessions")
    sdir, _, msg = app.start_session(None, app.MOCK)
    assert "MOCK" in msg
    out = app.apply_request(sdir, "add strings at 100 bpm", app.MOCK)
    assert "MOCK OUTPUT" in out["status"] and out["audio"]
    assert ["instrument:strings", "include", "preference", 1] in out["constraints"]
    clar = app.apply_request(sdir, "make it faster", app.MOCK)
    assert "clarification" in clar["status"] and clar["audio"] is None
