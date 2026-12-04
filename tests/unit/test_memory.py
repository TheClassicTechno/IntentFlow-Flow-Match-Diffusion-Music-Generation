"""Behavioral tests for creative-state transitions."""

import copy
import json

import pytest

from intentflow.memory import APPLIED, CLARIFICATION, NOOP, REJECTED, apply_patch, new_state
from intentflow.schemas import (
    EXCLUDE,
    INCLUDE,
    CreativeState,
    InstructionPatch,
    Operation,
    OpType,
    Priority,
    ValidationError,
)

L, P = Priority.LOCKED, Priority.PREFERENCE


def patch(*ops: Operation, text: str = "req") -> InstructionPatch:
    return InstructionPatch(request_text=text, operations=ops)


def add(name: str) -> Operation:
    return Operation(OpType.ADD_INSTRUMENT, value=name)


def remove(name: str) -> Operation:
    return Operation(OpType.REMOVE_INSTRUMENT, value=name)


def set_(key: str, value, priority=P, force=False) -> Operation:
    return Operation(OpType.SET, key=key, value=value, priority=priority, force=force)


@pytest.fixture
def s0() -> CreativeState:
    return new_state("sess-1", "orig-1", "abc123")


def run_reference_trajectory(s0: CreativeState) -> list:
    """T1 strings + melody + 100 BPM; T2 nostalgic; T3 electronic percussion."""
    t1 = apply_patch(s0, patch(add("strings"), set_("melody", True, L), set_("tempo_bpm", 100)))
    t2 = apply_patch(t1.state, patch(set_("mood", "nostalgic")))
    t3 = apply_patch(t2.state, patch(add("electronic percussion")))
    return [t1, t2, t3]


def test_initial_state_is_empty(s0):
    assert s0.turn_index == 0
    assert s0.constraints == ()
    assert s0.history == ()


def test_three_turn_carry_over(s0):
    t1, t2, t3 = run_reference_trajectory(s0)
    assert [o.status for o in (t1, t2, t3)] == [APPLIED] * 3
    final = t3.state.active()
    assert final["instrument:strings"].value == INCLUDE
    assert final["melody"].value is True and final["melody"].priority is L
    assert final["tempo_bpm"].value == 100
    assert final["mood"].value == "nostalgic"
    assert final["instrument:electronic percussion"].value == INCLUDE
    assert t3.state.turn_index == 3
    # Provenance records the turn each constraint was introduced.
    assert final["instrument:strings"].provenance_turn == 1
    assert final["mood"].provenance_turn == 2
    # Turn 3 reports earlier constraints as carried over, not new.
    assert set(t3.carried_over) == {"instrument:strings", "melody", "tempo_bpm", "mood"}
    assert t3.added == ("instrument:electronic percussion",)


def test_remove_instrument_records_explicit_absence(s0):
    *_, t3 = run_reference_trajectory(s0)
    t4 = apply_patch(t3.state, patch(remove("strings")))
    assert t4.status == APPLIED
    assert t4.state.get("instrument:strings").value == EXCLUDE
    assert t4.updated == ("instrument:strings",)
    # A later unrelated turn must not resurrect the removed instrument.
    t5 = apply_patch(t4.state, patch(set_("mood", "warm")))
    assert t5.state.get("instrument:strings").value == EXCLUDE


def test_flexible_tempo_override_supersedes(s0):
    *_, t3 = run_reference_trajectory(s0)
    t4 = apply_patch(t3.state, patch(set_("tempo_bpm", 84)))
    assert t4.status == APPLIED
    assert t4.state.get("tempo_bpm").value == 84
    assert t4.updated == ("tempo_bpm",)
    event = t4.events[0]
    assert event.action == "updated" and event.old["value"] == 100 and event.new["value"] == 84


def test_locked_conflict_requires_clarification_and_keeps_state(s0):
    t1 = apply_patch(s0, patch(set_("tempo_bpm", 100, L)))
    t2 = apply_patch(t1.state, patch(set_("tempo_bpm", 120)))
    assert t2.status == CLARIFICATION
    assert not t2.should_generate
    assert t2.state is t1.state
    assert "locked" in t2.message


def test_lock_does_not_silently_unlock_when_restated_as_preference(s0):
    t1 = apply_patch(s0, patch(set_("melody", True, L)))
    t2 = apply_patch(t1.state, patch(set_("melody", True, P)))
    assert t2.state.get("melody").priority is L
    assert t2.status == NOOP


def test_forced_change_to_locked_value(s0):
    t1 = apply_patch(s0, patch(set_("tempo_bpm", 100, L)))
    t2 = apply_patch(t1.state, patch(set_("tempo_bpm", 120, L, force=True)))
    assert t2.status == APPLIED
    assert t2.state.get("tempo_bpm").value == 120


def test_unlock_then_change(s0):
    t1 = apply_patch(s0, patch(set_("tempo_bpm", 100, L)))
    t2 = apply_patch(t1.state, patch(Operation(OpType.UNLOCK, key="tempo_bpm")))
    assert t2.state.get("tempo_bpm").priority is P
    assert t2.state.get("tempo_bpm").value == 100
    t3 = apply_patch(t2.state, patch(set_("tempo_bpm", 90)))
    assert t3.status == APPLIED and t3.state.get("tempo_bpm").value == 90


def test_release_deactivates(s0):
    t1 = apply_patch(s0, patch(set_("mood", "nostalgic")))
    t2 = apply_patch(t1.state, patch(Operation(OpType.RELEASE, key="mood")))
    assert t2.state.get("mood") is None
    assert t2.released == ("mood",)


def test_release_missing_constraint_needs_clarification(s0):
    out = apply_patch(s0, patch(Operation(OpType.RELEASE, key="mood")))
    assert out.status == CLARIFICATION


def test_clarification_patch_does_not_change_state(s0):
    p = InstructionPatch(request_text="faster", clarification="How fast?")
    out = apply_patch(s0, p)
    assert out.status == CLARIFICATION and out.state is s0 and out.message == "How fast?"


def test_empty_patch_needs_clarification(s0):
    assert apply_patch(s0, patch()).status == CLARIFICATION


@pytest.mark.parametrize("bpm", [10, 500, 99.5, "100", True])
def test_invalid_bpm_rejected_atomically(s0, bpm):
    t1 = apply_patch(s0, patch(add("piano")))
    out = apply_patch(t1.state, patch(add("strings"), set_("tempo_bpm", bpm)))
    assert out.status == REJECTED
    assert out.state is t1.state  # strings were NOT partially applied


def test_unsupported_key_rejected(s0):
    out = apply_patch(s0, patch(set_("loudness", 3)))
    assert out.status == REJECTED


def test_set_on_instrument_key_rejected(s0):
    out = apply_patch(s0, patch(set_("instrument:strings", "include")))
    assert out.status == REJECTED


def test_duplicate_instruments_normalized(s0):
    out = apply_patch(s0, patch(add("Strings"), add("  strings ")))
    assert out.status == APPLIED
    assert [c.key for c in out.state.constraints] == ["instrument:strings"]


def test_add_and_remove_same_instrument_in_one_request_is_conflict(s0):
    out = apply_patch(s0, patch(add("strings"), remove("strings")))
    assert out.status == CLARIFICATION


def test_noop_preserves_state(s0):
    t1, _, _ = run_reference_trajectory(s0)
    out = apply_patch(t1.state, patch(Operation(OpType.NOOP)))
    assert out.status == NOOP and out.should_generate
    assert out.state.constraints == t1.state.constraints
    assert out.state.turn_index == t1.state.turn_index + 1


def test_input_state_never_mutated(s0):
    t1, _, _ = run_reference_trajectory(s0)
    snapshot = copy.deepcopy(t1.state.to_dict())
    apply_patch(t1.state, patch(remove("strings"), set_("tempo_bpm", 70)))
    assert t1.state.to_dict() == snapshot


def test_serialization_roundtrip(s0):
    *_, t3 = run_reference_trajectory(s0)
    blob = json.dumps(t3.state.to_dict())
    restored = CreativeState.from_dict(json.loads(blob))
    assert restored == t3.state


def test_deserialization_rejects_bad_schema_and_values(s0):
    data = s0.to_dict()
    with pytest.raises(ValidationError):
        CreativeState.from_dict({**data, "schema_version": "v0"})
    bad = {
        **data,
        "constraints": [
            {"key": "tempo_bpm", "value": 999, "priority": "preference", "provenance_turn": 1}
        ],
    }
    with pytest.raises(ValidationError):
        CreativeState.from_dict(bad)


def test_session_isolation():
    a = new_state("a", "orig", "h")
    b = new_state("b", "orig", "h")
    a1 = apply_patch(a, patch(add("strings")))
    assert b.constraints == ()
    assert a1.state.session_id == "a"
