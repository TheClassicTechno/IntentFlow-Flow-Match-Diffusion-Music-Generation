"""Generation boundary: request/result types, backend protocol and a test-only mock.

The mock never produces music and every result it returns carries ``is_mock=True`` so
it cannot be mistaken for, or counted as, real model output.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import soundfile as sf

OK = "ok"
FAILED = "failed"


@dataclass(frozen=True)
class GenerationSettings:
    """Model settings that must be identical across experimental arms."""

    model: str = "acestep-v15-turbo"
    task_type: str = "cover"
    inference_steps: int = 8
    shift: float = 3.0  # upstream recommendation for turbo checkpoints
    infer_method: str = "ode"
    audio_cover_strength: float = 1.0
    cover_noise_strength: float = 0.2  # upstream Gradio default for cover
    audio_format: str = "wav"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GenerationRequest:
    """One audio-to-audio edit request."""

    caption: str
    source_path: Path
    seed: int
    settings: GenerationSettings
    output_dir: Path

    def validate(self) -> None:
        """Raise ``ValueError`` if the request cannot be sent to a backend."""
        if not self.caption.strip():
            raise ValueError("caption is empty")
        if not self.source_path.is_file():
            raise ValueError(f"source audio not found: {self.source_path}")
        if not 0 <= self.seed < 2**32:
            raise ValueError(f"seed {self.seed} must be in [0, 2^32)")


@dataclass(frozen=True)
class GenerationResult:
    """Outcome of one generation call."""

    status: str  # ok | failed
    backend: str
    is_mock: bool
    audio_path: Path | None = None
    elapsed_s: float = 0.0
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == OK

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "backend": self.backend,
            "is_mock": self.is_mock,
            "audio_path": str(self.audio_path) if self.audio_path else None,
            "elapsed_s": round(self.elapsed_s, 3),
            "error": self.error,
            "metadata": self.metadata,
        }


class Generator(Protocol):
    """Backend interface. Implementations must not silently fall back to another backend."""

    name: str
    is_mock: bool

    def generate(self, request: GenerationRequest) -> GenerationResult: ...


def sha256_file(path: Path) -> str:
    """Hex SHA-256 of a file's bytes."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_audio_file(path: Path, min_seconds: float = 1.0) -> tuple[int, float]:
    """Check that ``path`` decodes, is non-silent and long enough; return (sr, seconds)."""
    try:
        data, sr = sf.read(str(path), always_2d=True)
    except Exception as exc:  # soundfile raises several backend-specific error types
        raise ValueError(f"output audio does not decode: {path}: {exc}") from exc
    seconds = len(data) / sr
    if seconds < min_seconds:
        raise ValueError(f"output audio too short ({seconds:.2f}s): {path}")
    if float(np.max(np.abs(data))) < 1e-4:
        raise ValueError(f"output audio is silent: {path}")
    return sr, seconds


class MockGenerator:
    """TEST-ONLY deterministic fake. Output is a tone derived from the caption hash."""

    name = "mock"
    is_mock = True

    def __init__(self, fail_on_call: int | None = None) -> None:
        self.calls: list[GenerationRequest] = []
        self._fail_on_call = fail_on_call

    def generate(self, request: GenerationRequest) -> GenerationResult:
        request.validate()
        self.calls.append(request)
        start = time.perf_counter()
        if self._fail_on_call is not None and len(self.calls) == self._fail_on_call:
            return GenerationResult(FAILED, self.name, True, error="mock failure (injected)")
        data, sr = sf.read(str(request.source_path), always_2d=True)
        digest = hashlib.sha256(f"{request.caption}|{request.seed}".encode()).digest()
        freq = 220.0 + digest[0]
        t = np.arange(len(data)) / sr
        tone = 0.1 * np.sin(2 * np.pi * freq * t)
        mixed = 0.7 * data.mean(axis=1) + tone
        request.output_dir.mkdir(parents=True, exist_ok=True)
        out = request.output_dir / f"MOCK_{digest.hex()[:12]}.wav"
        sf.write(str(out), mixed.astype(np.float32), sr)
        return GenerationResult(
            OK,
            self.name,
            True,
            audio_path=out,
            elapsed_s=time.perf_counter() - start,
            metadata={"note": "MOCK OUTPUT - not model generated"},
        )
