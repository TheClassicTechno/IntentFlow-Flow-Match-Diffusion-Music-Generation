"""Validated domain types for IntentFlow.

All types are frozen dataclasses. State transitions live in ``memory.py`` and always
return new objects; nothing here mutates an existing instance.

Constraint keys
---------------
Each active constraint is stored under a key:

* ``tempo_bpm``  -> int BPM in [BPM_MIN, BPM_MAX]
* ``melody``     -> bool (True = preserve the original melody)
* ``mood``       -> short lowercase descriptor, e.g. "nostalgic"
* ``key``        -> musical key, e.g. "c major"
* ``instrument:<name>`` -> "include" | "exclude"

Instruments get one key each so that removing an instrument is an explicit absence
constraint ("exclude") that later turns cannot silently undo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

STATE_SCHEMA_VERSION = "intentflow.state/1"

# Documented BPM validity range. Wide enough for slow ballads and fast dance music,
# narrow enough to reject obvious parse errors (e.g. "1000 bpm").
BPM_MIN = 40
BPM_MAX = 220

INCLUDE = "include"
EXCLUDE = "exclude"
INSTRUMENT_PREFIX = "instrument:"

_NAME_RE = re.compile(r"^[a-z][a-z0-9 \-]{0,39}$")
_KEY_RE = re.compile(r"^[a-g](#|b)? (major|minor)$")


class ValidationError(ValueError):
    """Raised when a value or patch violates the domain schema."""


class Priority(StrEnum):
    """Whether a constraint may be changed without explicit confirmation."""

    LOCKED = "locked"
    PREFERENCE = "preference"


class OpType(StrEnum):
    """Supported patch operations."""

    SET = "set"  # set/update tempo, melody, mood or key
    ADD_INSTRUMENT = "add_instrument"
    REMOVE_INSTRUMENT = "remove_instrument"
    UNLOCK = "unlock"  # keep the value but make it a flexible preference
    RELEASE = "release"  # deactivate the constraint entirely
    NOOP = "noop"


SCALAR_ATTRIBUTES = ("tempo_bpm", "melody", "mood", "key")


def instrument_key(name: str) -> str:
    """Return the constraint key for an instrument name (validated, normalized)."""
    return INSTRUMENT_PREFIX + normalize_name(name)


def normalize_name(raw: str) -> str:
    """Lowercase, collapse whitespace and validate a short descriptor."""
    if not isinstance(raw, str):
        raise ValidationError(f"expected a string, got {type(raw).__name__}")
    name = " ".join(raw.strip().lower().split())
    if not _NAME_RE.match(name):
        raise ValidationError(f"invalid name {raw!r}: use 1-40 letters, digits, spaces or hyphens")
    return name


def validate_value(key: str, value: Any) -> Any:
    """Validate and normalize a constraint value for ``key``; raise ValidationError."""
    if key == "tempo_bpm":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(f"tempo_bpm must be an integer, got {value!r}")
        if not BPM_MIN <= value <= BPM_MAX:
            raise ValidationError(f"tempo_bpm {value} outside supported range {BPM_MIN}-{BPM_MAX}")
        return value
    if key == "melody":
        if not isinstance(value, bool):
            raise ValidationError(f"melody must be true/false, got {value!r}")
        return value
    if key == "mood":
        return normalize_name(value)
    if key == "key":
        normalized = " ".join(str(value).strip().lower().split())
        if not _KEY_RE.match(normalized):
            raise ValidationError(f"invalid key {value!r}; expected e.g. 'C major' or 'F# minor'")
        return normalized
    if key.startswith(INSTRUMENT_PREFIX):
        if value not in (INCLUDE, EXCLUDE):
            raise ValidationError(f"instrument value must be include/exclude, got {value!r}")
        return value
    raise ValidationError(f"unsupported constraint key {key!r}")


def is_supported_key(key: str) -> bool:
    """Return True if ``key`` names a supported constraint."""
    if key in SCALAR_ATTRIBUTES:
        return True
    if key.startswith(INSTRUMENT_PREFIX):
        try:
            normalize_name(key[len(INSTRUMENT_PREFIX) :])
        except ValidationError:
            return False
        return True
    return False


@dataclass(frozen=True)
class Constraint:
    """One active creative requirement."""

    key: str
    value: Any
    priority: Priority
    provenance_turn: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "priority": self.priority.value,
            "provenance_turn": self.provenance_turn,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Constraint:
        key = data["key"]
        if not is_supported_key(key):
            raise ValidationError(f"unsupported constraint key {key!r}")
        return cls(
            key=key,
            value=validate_value(key, data["value"]),
            priority=Priority(data["priority"]),
            provenance_turn=int(data["provenance_turn"]),
        )


@dataclass(frozen=True)
class AuditEvent:
    """A single recorded change to the creative state."""

    turn: int
    action: str  # "added" | "updated" | "unlocked" | "released" | "noop"
    key: str | None
    old: dict[str, Any] | None
    new: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn": self.turn,
            "action": self.action,
            "key": self.key,
            "old": self.old,
            "new": self.new,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuditEvent:
        return cls(
            turn=int(data["turn"]),
            action=str(data["action"]),
            key=data.get("key"),
            old=data.get("old"),
            new=data.get("new"),
        )


@dataclass(frozen=True)
class CreativeState:
    """Versioned, immutable creative state for one session/arm.

    ``constraints`` holds only active constraints; released/superseded values are
    retained in ``history`` for auditing.
    """

    session_id: str
    original_audio_id: str
    original_audio_sha256: str
    turn_index: int = 0
    constraints: tuple[Constraint, ...] = ()
    history: tuple[AuditEvent, ...] = ()
    schema_version: str = STATE_SCHEMA_VERSION

    def get(self, key: str) -> Constraint | None:
        """Return the active constraint for ``key`` or None."""
        for constraint in self.constraints:
            if constraint.key == key:
                return constraint
        return None

    def active(self) -> dict[str, Constraint]:
        """Active constraints keyed by constraint key (a fresh dict)."""
        return {c.key: c for c in self.constraints}

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "session_id": self.session_id,
            "original_audio_id": self.original_audio_id,
            "original_audio_sha256": self.original_audio_sha256,
            "turn_index": self.turn_index,
            "constraints": [c.to_dict() for c in self.constraints],
            "history": [e.to_dict() for e in self.history],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CreativeState:
        version = data.get("schema_version")
        if version != STATE_SCHEMA_VERSION:
            raise ValidationError(
                f"unsupported state schema {version!r}; expected {STATE_SCHEMA_VERSION}"
            )
        constraints = tuple(Constraint.from_dict(c) for c in data.get("constraints", []))
        keys = [c.key for c in constraints]
        if len(keys) != len(set(keys)):
            raise ValidationError("duplicate constraint keys in state")
        return cls(
            session_id=str(data["session_id"]),
            original_audio_id=str(data["original_audio_id"]),
            original_audio_sha256=str(data["original_audio_sha256"]),
            turn_index=int(data["turn_index"]),
            constraints=constraints,
            history=tuple(AuditEvent.from_dict(e) for e in data.get("history", [])),
        )


@dataclass(frozen=True)
class Operation:
    """One requested change. ``force`` confirms an intentional change to a locked value."""

    op: OpType
    key: str | None = None
    value: Any = None
    priority: Priority = Priority.PREFERENCE
    force: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "op": self.op.value,
            "key": self.key,
            "value": self.value,
            "priority": self.priority.value,
            "force": self.force,
        }


@dataclass(frozen=True)
class InstructionPatch:
    """Parsed form of one user request.

    If ``clarification`` is set, the request must not be applied or generated; the
    message explains what the user needs to clarify.
    """

    request_text: str
    operations: tuple[Operation, ...] = ()
    clarification: str | None = None
    parser: str = "structured"

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_text": self.request_text,
            "operations": [o.to_dict() for o in self.operations],
            "clarification": self.clarification,
            "parser": self.parser,
        }


@dataclass(frozen=True)
class MetricResult:
    """Outcome of one audio check. ``unknown`` and ``error`` never count as pass."""

    name: str
    status: str  # pass | fail | unknown | not_applicable | error
    value: float | None = None
    target: float | None = None
    threshold: float | None = None
    explanation: str = ""
    method_version: str = ""
    diagnostic_only: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    VALID_STATUSES = ("pass", "fail", "unknown", "not_applicable", "error")

    def __post_init__(self) -> None:
        if self.status not in self.VALID_STATUSES:
            raise ValidationError(f"invalid metric status {self.status!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "value": self.value,
            "target": self.target,
            "threshold": self.threshold,
            "explanation": self.explanation,
            "method_version": self.method_version,
            "diagnostic_only": self.diagnostic_only,
            "details": self.details,
        }
