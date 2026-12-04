"""Turn user requests into validated ``InstructionPatch`` objects.

Two deterministic paths are provided:

* ``parse_structured``: JSON/dict input with an explicit list of operations.
* ``RuleParser``: a small, honest keyword parser for a fixed vocabulary. It does not
  "understand" arbitrary language: anything it cannot map is returned as a
  clarification rather than guessed.

Supported phrasings (case-insensitive), split on commas/"and"/"then"/";":
  add/with/include <instrument>              -> add instrument (preference)
  remove/drop/without/no <instrument>        -> remove instrument (explicit absence)
  keep/preserve (the original) melody        -> melody=True (locked)
  <N> bpm | tempo <N>                        -> tempo (locked if "keep"/"lock"/"exactly")
  change/set tempo to <N> anyway             -> forced tempo change
  make it <mood> | <mood> mood | more <mood> -> mood (preference)
  in <key> major/minor                       -> key (preference)
  unlock <attr> | release/forget <attr>      -> unlock / release
  keep everything | same again | no changes  -> no-op
  faster/slower without a number             -> clarification (ambiguous)
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

from .schemas import (
    InstructionPatch,
    Operation,
    OpType,
    Priority,
    ValidationError,
    normalize_name,
    validate_value,
)

INSTRUMENTS: dict[str, str] = {
    # surface form -> canonical name
    "electronic percussion": "electronic percussion",
    "electronic drums": "electronic percussion",
    "drum machine": "electronic percussion",
    "acoustic drums": "drums",
    "drums": "drums",
    "percussion": "percussion",
    "string section": "strings",
    "strings": "strings",
    "violins": "strings",
    "violin": "violin",
    "cello": "cello",
    "piano": "piano",
    "synth pad": "synth pad",
    "synth": "synth",
    "acoustic guitar": "acoustic guitar",
    "electric guitar": "electric guitar",
    "guitar": "guitar",
    "bass": "bass",
    "flute": "flute",
    "harp": "harp",
    "choir": "choir",
    "brass": "brass",
}

MOODS = (
    "nostalgic",
    "melancholic",
    "sad",
    "happy",
    "joyful",
    "uplifting",
    "calm",
    "peaceful",
    "dreamy",
    "dark",
    "energetic",
    "epic",
    "romantic",
    "warm",
    "tense",
    "playful",
    "hopeful",
    "mysterious",
)

ATTRIBUTE_ALIASES = {
    "tempo": "tempo_bpm",
    "bpm": "tempo_bpm",
    "melody": "melody",
    "mood": "mood",
    "key": "key",
}

_SPLIT_RE = re.compile(r"\s*(?:,|;|\band then\b|\bthen\b|\band\b)\s*")
_BPM_RE = re.compile(r"(?:\btempo\s*(?:of|at|to)?\s*(\d{1,4})\b|\b(\d{1,4})\s*bpm\b)")
_KEY_RE = re.compile(r"\bin\s+([a-g](?:#|b)?)\s+(major|minor)\b")
_LOCK_WORDS = ("keep", "lock", "exactly", "must", "stay at", "maintain")
_FORCE_WORDS = ("anyway", "override", "i'm sure", "confirm")
_NOOP_PHRASES = ("keep everything", "same again", "no changes", "no change", "try again")


class InstructionParser(Protocol):
    """Anything that converts free text into a validated patch."""

    def parse(self, text: str) -> InstructionPatch: ...


def _instrument_in(clause: str) -> str | None:
    """Return the canonical instrument mentioned in ``clause`` (longest match wins)."""
    for surface in sorted(INSTRUMENTS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(surface)}\b", clause):
            return INSTRUMENTS[surface]
    return None


class RuleParser:
    """Deterministic keyword parser over a fixed, documented vocabulary."""

    name = "rule/1"

    def parse(self, text: str) -> InstructionPatch:
        normalized = " ".join(text.strip().lower().split())
        if not normalized:
            return self._clarify(text, "The request is empty.")
        if any(p in normalized for p in _NOOP_PHRASES):
            return InstructionPatch(text, (Operation(OpType.NOOP),), parser=self.name)

        ops: list[Operation] = []
        for clause in filter(None, _SPLIT_RE.split(normalized)):
            try:
                clause_ops = self._parse_clause(clause)
            except ValidationError as exc:
                return self._clarify(text, f"Could not use {clause!r}: {exc}")
            if clause_ops is None:
                continue
            if isinstance(clause_ops, str):
                return self._clarify(text, clause_ops)
            ops.extend(clause_ops)

        if not ops:
            return self._clarify(
                text,
                "I could not map this request to a supported change (instrument, tempo, "
                "melody, mood or key). Please rephrase.",
            )
        return InstructionPatch(text, tuple(ops), parser=self.name)

    def _clarify(self, text: str, message: str) -> InstructionPatch:
        return InstructionPatch(text, (), clarification=message, parser=self.name)

    def _parse_clause(self, clause: str) -> list[Operation] | str | None:
        """Return operations, a clarification message, or None if nothing matched."""
        ops: list[Operation] = []
        locked = any(w in clause for w in _LOCK_WORDS)
        force = any(w in clause for w in _FORCE_WORDS)

        release = re.match(r"^(?:unlock|release|forget|drop the|any)\s+(?:the\s+)?(\w+)", clause)
        if release and release.group(1) in ATTRIBUTE_ALIASES:
            op = OpType.UNLOCK if clause.startswith("unlock") else OpType.RELEASE
            return [Operation(op, key=ATTRIBUTE_ALIASES[release.group(1)])]

        bpm = _BPM_RE.search(clause)
        if bpm:
            value = int(bpm.group(1) or bpm.group(2))
            priority = Priority.LOCKED if locked else Priority.PREFERENCE
            validate_value("tempo_bpm", value)
            ops.append(Operation(OpType.SET, "tempo_bpm", value, priority, force=force))
        elif re.search(r"\b(faster|slower|speed up|slow down)\b", clause):
            return "How fast? Please give a target tempo in BPM (e.g. '90 bpm')."

        if "melody" in clause and re.search(r"\b(keep|preserve|maintain|retain)\b", clause):
            ops.append(Operation(OpType.SET, "melody", True, Priority.LOCKED))

        key = _KEY_RE.search(clause)
        if key:
            ops.append(Operation(OpType.SET, "key", f"{key.group(1)} {key.group(2)}"))

        instrument = _instrument_in(clause)
        if instrument:
            if re.search(r"\b(remove|drop|without|no|lose|cut|mute)\b", clause):
                ops.append(Operation(OpType.REMOVE_INSTRUMENT, value=instrument))
            elif re.search(r"\b(add|with|include|bring in|layer|keep)\b", clause):
                ops.append(Operation(OpType.ADD_INSTRUMENT, value=instrument))
            else:
                return f"Should {instrument!r} be added or removed?"

        for mood in MOODS:
            if re.search(rf"\b{mood}\b", clause):
                ops.append(Operation(OpType.SET, "mood", mood))
                break

        return ops or None


def parse_structured(data: str | dict[str, Any], request_text: str = "") -> InstructionPatch:
    """Parse explicit structured input; raise ``ValidationError`` on malformed data.

    Format: ``{"request_text": str, "operations": [{"op": "...", "key": ..., "value": ...,
    "priority": "locked|preference", "force": bool}]}``. Unknown fields are rejected.
    """
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"malformed JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValidationError("structured input must be a JSON object")
    unknown = set(data) - {"request_text", "operations"}
    if unknown:
        raise ValidationError(f"unknown top-level fields: {sorted(unknown)}")
    raw_ops = data.get("operations")
    if not isinstance(raw_ops, list) or not raw_ops:
        raise ValidationError("'operations' must be a non-empty list")

    ops: list[Operation] = []
    allowed = {"op", "key", "value", "priority", "force"}
    for raw in raw_ops:
        if not isinstance(raw, dict) or set(raw) - allowed:
            raise ValidationError(f"invalid operation {raw!r}")
        try:
            op = OpType(raw["op"])
            priority = Priority(raw.get("priority", Priority.PREFERENCE.value))
        except (KeyError, ValueError) as exc:
            raise ValidationError(f"invalid operation {raw!r}") from exc
        value = raw.get("value")
        if op in (OpType.ADD_INSTRUMENT, OpType.REMOVE_INSTRUMENT):
            value = normalize_name(value)
        force = raw.get("force", False)
        if not isinstance(force, bool):
            raise ValidationError("'force' must be a boolean")
        ops.append(Operation(op, raw.get("key"), value, priority, force))
    text = data.get("request_text") or request_text
    return InstructionPatch(str(text), tuple(ops), parser="structured/1")
