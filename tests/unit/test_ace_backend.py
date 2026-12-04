"""Contract tests for the real-backend adapter using a fake worker process."""

import json
import sys
from pathlib import Path

import pytest

from intentflow.ace_backend import AceStepBackend, BackendError, default_command
from intentflow.audio_fixtures import render_melody, write_wav
from intentflow.generator import GenerationRequest, GenerationSettings

FAKE = Path(__file__).resolve().parents[1] / "fixtures" / "fake_worker.py"


@pytest.fixture
def source(tmp_path):
    return write_wav(tmp_path / "src.wav", render_melody(bpm=100)[: 44100 * 3])


def make_backend(monkeypatch, mode, tmp_path, **kw):
    monkeypatch.setenv("FAKE_WORKER_MODE", mode)
    monkeypatch.setenv("FAKE_WORKER_LOG", str(tmp_path / "requests.jsonl"))
    return AceStepBackend(
        command=[sys.executable, str(FAKE)], startup_timeout_s=30, request_timeout_s=30, **kw
    )


def request(source, tmp_path, seed=7, caption="instrumental, with strings"):
    return GenerationRequest(caption, source, seed, GenerationSettings(), tmp_path / "out")


def test_success_maps_request_and_validates_output(monkeypatch, tmp_path, source):
    with make_backend(monkeypatch, "ok", tmp_path) as backend:
        result = backend.generate(request(source, tmp_path, seed=42))
    assert result.ok and not result.is_mock
    assert result.audio_path.is_file()
    assert result.metadata["seed_requested"] == 42 and result.metadata["seed_used"] == 42
    sent = json.loads((tmp_path / "requests.jsonl").read_text().splitlines()[0])
    assert sent["caption"] == "instrumental, with strings"
    assert sent["src_audio"] == str(source.resolve())
    assert sent["settings"]["task_type"] == "cover"
    assert sent["settings"]["inference_steps"] == 8


def test_upstream_error_is_reported_not_hidden(monkeypatch, tmp_path, source):
    with make_backend(monkeypatch, "upstream", tmp_path) as backend:
        result = backend.generate(request(source, tmp_path))
    assert not result.ok and not result.is_mock
    assert "CUDA out of memory" in result.error
    assert result.audio_path is None


@pytest.mark.parametrize("mode", ["bad_output", "silent"])
def test_invalid_output_fails(monkeypatch, tmp_path, source, mode):
    with make_backend(monkeypatch, mode, tmp_path) as backend:
        result = backend.generate(request(source, tmp_path))
    assert not result.ok and "invalid output" in result.error


def test_missing_source_raises_before_calling_worker(monkeypatch, tmp_path):
    backend = make_backend(monkeypatch, "ok", tmp_path)
    with pytest.raises(ValueError, match="source audio not found"):
        backend.generate(request(tmp_path / "nope.wav", tmp_path))
    assert backend._proc is None  # never launched


def test_init_failure_raises(monkeypatch, tmp_path):
    with pytest.raises(BackendError, match="no checkpoint"):
        make_backend(monkeypatch, "init_fail", tmp_path).start()


def test_worker_crash_yields_failed_result(monkeypatch, tmp_path, source):
    with make_backend(monkeypatch, "crash", tmp_path) as backend:
        result = backend.generate(request(source, tmp_path))
    assert not result.ok and "exited unexpectedly" in result.error


def test_missing_executable_raises_actionable_error(tmp_path):
    backend = AceStepBackend(command=[str(tmp_path / "no-such-binary")])
    with pytest.raises(BackendError, match="could not launch"):
        backend.start()


def test_invalid_seed_rejected(monkeypatch, tmp_path, source):
    with pytest.raises(ValueError, match="seed"):
        make_backend(monkeypatch, "ok", tmp_path).generate(request(source, tmp_path, seed=-1))


def test_default_command_uses_upstream_env(tmp_path):
    cmd = default_command(tmp_path, "acestep-v15-turbo", "mps")
    assert cmd[:3] == ["uv", "run", "--project"]
    assert "--config-path" in cmd and "acestep-v15-turbo" in cmd and "mps" in cmd
