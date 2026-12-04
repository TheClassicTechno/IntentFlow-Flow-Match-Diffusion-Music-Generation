"""Deterministic prompt rendering for the experimental arms.

All arms share one renderer and one caption template so that the *only* difference
between arms is which constraints they are given:

* ``latest_only``  - constraints stated in the latest request only (baseline).
* ``structured``   - all active constraints from ``CreativeState`` (intervention).
* ``full_history`` - every constraint ever stated, concatenated in order with no
  conflict resolution, plus all raw user requests (conversation-memory comparator).

Constraints are passed only through caption text: no arm sets the model's BPM/key
metadata fields, so the comparison isolates prompt content. Absence phrases such as
"no strings" are requests to the model, not guarantees.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .schemas import (
    EXCLUDE,
    INCLUDE,
    INSTRUMENT_PREFIX,
    CreativeState,
    InstructionPatch,
    OpType,
    instrument_key,
)

MAX_CAPTION_CHARS = 512  # ACE-Step 1.5 documented caption limit
PROMPT_TEMPLATE_VERSION = "caption/1"


class PromptMode(StrEnum):
    LATEST_ONLY = "latest_only"
    STRUCTURED = "structured"
    FULL_HISTORY = "full_history"


class PromptTooLongError(ValueError):
    """Raised instead of silently truncating a caption past the model limit."""


@dataclass(frozen=True)
class PromptSpec:
    """Rendered model input for one turn."""

    mode: PromptMode
    caption: str
    constraint_items: tuple[tuple[str, Any], ...]
    template_version: str = PROMPT_TEMPLATE_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "caption": self.caption,
            "constraint_items": [list(item) for item in self.constraint_items],
            "template_version": self.template_version,
        }


def patch_items(patch: InstructionPatch) -> list[tuple[str, Any]]:
    """(key, value) pairs a single patch states, ignoring unlock/release/no-op."""
    items: list[tuple[str, Any]] = []
    for op in patch.operations:
        if op.op is OpType.SET and op.key is not None:
            items.append((op.key, op.value))
        elif op.op is OpType.ADD_INSTRUMENT:
            items.append((instrument_key(str(op.value)), INCLUDE))
        elif op.op is OpType.REMOVE_INSTRUMENT:
            items.append((instrument_key(str(op.value)), EXCLUDE))
    return items


def state_items(state: CreativeState) -> list[tuple[str, Any]]:
    """(key, value) pairs for all active constraints, in state order."""
    return [(c.key, c.value) for c in state.constraints]


def describe(items: Iterable[tuple[str, Any]]) -> str:
    """Render constraint items as comma-separated descriptive caption phrases."""
    included: list[str] = []
    excluded: list[str] = []
    other: list[str] = []
    for key, value in items:
        if key.startswith(INSTRUMENT_PREFIX):
            name = key[len(INSTRUMENT_PREFIX) :]
            (included if value == INCLUDE else excluded).append(name)
        elif key == "mood":
            other.append(f"{value} mood")
        elif key == "tempo_bpm":
            other.append(f"{value} BPM")
        elif key == "key":
            other.append(f"in {value}")
        elif key == "melody" and value is True:
            other.append("faithful to the original melody")
    phrases: list[str] = []
    if included:
        phrases.append("with " + ", ".join(included))
    phrases.extend(other)
    phrases.extend(f"no {name}" for name in excluded)
    return ", ".join(phrases)


def _dedupe(items: Sequence[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """Drop exact repeats only; conflicting values are deliberately kept."""
    seen: set[tuple[str, str]] = set()
    out = []
    for key, value in items:
        marker = (key, repr(value))
        if marker not in seen:
            seen.add(marker)
            out.append((key, value))
    return out


def _caption(base: str, tags: str, requests: Sequence[str]) -> str:
    parts = [base.strip().rstrip(".")]
    if tags:
        parts.append(tags)
    joined = "; ".join(r.strip().rstrip(".") for r in requests if r.strip())
    caption = ", ".join(parts)
    if joined:
        caption += f". Requested change: {joined}."
    if len(caption) > MAX_CAPTION_CHARS:
        raise PromptTooLongError(
            f"caption has {len(caption)} chars (limit {MAX_CAPTION_CHARS}); shorten requests"
        )
    return caption


def render(
    mode: PromptMode,
    base_description: str,
    state: CreativeState,
    patches: Sequence[InstructionPatch],
) -> PromptSpec:
    """Render the caption for ``mode``.

    ``patches`` are the applied patches of this session in turn order; the last one is
    the current request. ``state`` must already include the latest patch.
    """
    if not patches:
        raise ValueError("render requires at least the current request's patch")
    latest = patches[-1]
    if mode is PromptMode.LATEST_ONLY:
        items = patch_items(latest)
        requests = [latest.request_text]
    elif mode is PromptMode.STRUCTURED:
        items = state_items(state)
        requests = [latest.request_text]
    elif mode is PromptMode.FULL_HISTORY:
        items = _dedupe([item for p in patches for item in patch_items(p)])
        requests = [p.request_text for p in patches]
    else:  # pragma: no cover - StrEnum exhausts modes
        raise ValueError(f"unknown mode {mode!r}")
    caption = _caption(base_description, describe(items), requests)
    return PromptSpec(mode=mode, caption=caption, constraint_items=tuple(items))
