"""Pure creative-state transitions.

``apply_patch`` never mutates its inputs. A patch is applied atomically: either every
operation succeeds and a new state is returned, or the original state is returned with
a clarification/rejection explaining why nothing changed.

Semantics (see CLAUDE.md):
* Omitted attributes remain active (carry-over).
* An explicit update supersedes a previous *preference* value.
* Changing a *locked* value requires ``force=True`` (explicit confirmation); otherwise
  the turn needs clarification and must not generate.
* ``release`` deactivates a constraint; ``unlock`` keeps the value as a preference.
* Removing an instrument records an explicit ``exclude`` constraint.
* ``noop`` advances the turn without erasing anything.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from .schemas import (
    EXCLUDE,
    INCLUDE,
    INSTRUMENT_PREFIX,
    AuditEvent,
    Constraint,
    CreativeState,
    InstructionPatch,
    Operation,
    OpType,
    Priority,
    ValidationError,
    instrument_key,
    is_supported_key,
    validate_value,
)

APPLIED = "applied"
NOOP = "noop"
CLARIFICATION = "clarification"
REJECTED = "rejected"


@dataclass(frozen=True)
class PatchOutcome:
    """Result of applying a patch. ``state`` is the input state unless status is applied/noop."""

    status: str
    state: CreativeState
    message: str = ""
    added: tuple[str, ...] = ()
    updated: tuple[str, ...] = ()
    released: tuple[str, ...] = ()
    unlocked: tuple[str, ...] = ()
    carried_over: tuple[str, ...] = ()
    events: tuple[AuditEvent, ...] = field(default_factory=tuple)

    @property
    def should_generate(self) -> bool:
        """Only applied or no-op turns may proceed to generation."""
        return self.status in (APPLIED, NOOP)

    def summary(self) -> dict[str, list[str]]:
        """Per-turn change summary: new vs carried-over vs overridden constraints."""
        return {
            "new": list(self.added),
            "overridden": list(self.updated),
            "released": list(self.released),
            "unlocked": list(self.unlocked),
            "carried_over": list(self.carried_over),
        }


def new_state(session_id: str, original_audio_id: str, original_audio_sha256: str) -> CreativeState:
    """Create an empty state bound to an immutable original recording."""
    return CreativeState(
        session_id=session_id,
        original_audio_id=original_audio_id,
        original_audio_sha256=original_audio_sha256,
    )


def _resolve(op: Operation) -> tuple[str | None, object]:
    """Map an operation to the (key, value) it targets after validation."""
    if op.op is OpType.NOOP:
        return None, None
    if op.op is OpType.ADD_INSTRUMENT:
        return instrument_key(str(op.value)), INCLUDE
    if op.op is OpType.REMOVE_INSTRUMENT:
        return instrument_key(str(op.value)), EXCLUDE
    if op.key is None or not is_supported_key(op.key):
        raise ValidationError(f"unsupported constraint key {op.key!r}")
    if op.op is OpType.SET:
        if op.key.startswith(INSTRUMENT_PREFIX):
            raise ValidationError("use add_instrument/remove_instrument for instruments")
        return op.key, validate_value(op.key, op.value)
    if op.op in (OpType.UNLOCK, OpType.RELEASE):
        return op.key, None
    raise ValidationError(f"unsupported operation {op.op!r}")


def _check_intra_patch_conflicts(
    resolved: list[tuple[Operation, str | None, object]],
) -> str | None:
    """Return a clarification message if one patch targets a key inconsistently."""
    seen: dict[str, tuple[OpType, object]] = {}
    for op, key, value in resolved:
        if key is None:
            continue
        prior = seen.get(key)
        if prior is not None and prior != (op.op, value):
            return f"Conflicting instructions for {key!r} in one request; please choose one."
        seen[key] = (op.op, value)
    return None


def apply_patch(state: CreativeState, patch: InstructionPatch) -> PatchOutcome:
    """Apply ``patch`` to ``state`` and return a new state plus a change summary."""
    if patch.clarification:
        return PatchOutcome(status=CLARIFICATION, state=state, message=patch.clarification)
    if not patch.operations:
        return PatchOutcome(
            status=CLARIFICATION, state=state, message="No supported instruction was found."
        )

    try:
        resolved = [(op, *_resolve(op)) for op in patch.operations]
    except ValidationError as exc:
        return PatchOutcome(status=REJECTED, state=state, message=str(exc))

    conflict = _check_intra_patch_conflicts(resolved)
    if conflict:
        return PatchOutcome(status=CLARIFICATION, state=state, message=conflict)

    turn = state.turn_index + 1
    active = state.active()
    events: list[AuditEvent] = []
    added: list[str] = []
    updated: list[str] = []
    released: list[str] = []
    unlocked: list[str] = []

    for op, key, value in resolved:
        if op.op is OpType.NOOP:
            continue
        assert key is not None  # guaranteed by _resolve for non-noop ops
        current = active.get(key)

        if op.op in (OpType.UNLOCK, OpType.RELEASE):
            if current is None:
                return PatchOutcome(
                    status=CLARIFICATION,
                    state=state,
                    message=f"There is no active constraint {key!r} to {op.op.value}.",
                )
            if op.op is OpType.RELEASE:
                del active[key]
                released.append(key)
                events.append(AuditEvent(turn, "released", key, current.to_dict(), None))
            else:
                new = dataclasses.replace(current, priority=Priority.PREFERENCE)
                active[key] = new
                unlocked.append(key)
                events.append(AuditEvent(turn, "unlocked", key, current.to_dict(), new.to_dict()))
            continue

        new = Constraint(key=key, value=value, priority=op.priority, provenance_turn=turn)
        if current is None:
            active[key] = new
            added.append(key)
            events.append(AuditEvent(turn, "added", key, None, new.to_dict()))
            continue
        if current.value == value and current.priority == op.priority:
            continue  # restating an existing constraint is a carry-over, not a change
        if current.priority is Priority.LOCKED and current.value != value and not op.force:
            return PatchOutcome(
                status=CLARIFICATION,
                state=state,
                message=(
                    f"{key!r} is locked at {current.value!r} (turn {current.provenance_turn}). "
                    f"Unlock it first or confirm the change to {value!r}."
                ),
            )
        if current.priority is Priority.LOCKED and current.value == value:
            # Same value restated as a preference must not silently unlock it.
            continue
        active[key] = new
        updated.append(key)
        events.append(AuditEvent(turn, "updated", key, current.to_dict(), new.to_dict()))

    changed = set(added) | set(updated) | set(released) | set(unlocked)
    carried = tuple(k for k in state.active() if k not in changed)
    status = APPLIED if changed else NOOP
    if not changed:
        events.append(AuditEvent(turn, "noop", None, None, None))

    # Preserve insertion order: carried-over constraints first, then new ones.
    ordered = tuple(active[k] for k in active)
    next_state = dataclasses.replace(
        state,
        turn_index=turn,
        constraints=ordered,
        history=state.history + tuple(events),
    )
    return PatchOutcome(
        status=status,
        state=next_state,
        added=tuple(added),
        updated=tuple(updated),
        released=tuple(released),
        unlocked=tuple(unlocked),
        carried_over=carried,
        events=tuple(events),
    )
