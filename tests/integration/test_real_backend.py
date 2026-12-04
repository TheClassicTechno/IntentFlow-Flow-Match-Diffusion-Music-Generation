"""Opt-in real ACE-Step inference test. Skipped unless INTENTFLOW_REAL_TESTS=1.

Requires the pinned upstream checkout + checkpoints (see README). Slow; local only.
"""

import os

import pytest

from intentflow.generator import GenerationRequest, GenerationSettings, validate_audio_file

pytestmark = pytest.mark.real
REAL = os.environ.get("INTENTFLOW_REAL_TESTS") == "1"


@pytest.mark.skipif(not REAL, reason="set INTENTFLOW_REAL_TESTS=1 to run real inference")
def test_real_cover_generation(tmp_path):
    from intentflow.ace_backend import AceStepBackend
    from intentflow.cli import DEFAULT_ORIGINAL

    with AceStepBackend(stderr_log=tmp_path / "worker.log") as backend:
        result = backend.generate(GenerationRequest(
            "instrumental solo piano piece, with strings", DEFAULT_ORIGINAL, 1234,
            GenerationSettings(), tmp_path / "out"))  # fmt: skip
    assert result.ok, result.error
    assert not result.is_mock
    _, seconds = validate_audio_file(result.audio_path)
    assert seconds > 10
