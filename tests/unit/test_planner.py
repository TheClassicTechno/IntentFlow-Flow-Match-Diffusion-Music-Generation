"""Tests for the deterministic rule parser and structured-input parser."""

import pytest

from intentflow.memory import APPLIED, CLARIFICATION, apply_patch, new_state
from intentflow.planner import RuleParser, parse_structured
from intentflow.schemas import EXCLUDE, INCLUDE, OpType, Priority, ValidationError

parser = RuleParser()


def ops_of(text: str):
    p = parser.parse(text)
    assert p.clarification is None, p.clarification
    return [(o.op, o.key, o.value, o.priority) for o in p.operations]


def test_turn1_strings_melody_tempo():
    ops = ops_of("Add strings and keep the original melody at 100 BPM")
    assert (OpType.ADD_INSTRUMENT, None, "strings", Priority.PREFERENCE) in ops
    assert (OpType.SET, "melody", True, Priority.LOCKED) in ops
    tempo = [o for o in ops if o[1] == "tempo_bpm"]
    assert tempo and tempo[0][2] == 100


def test_lock_words_lock_tempo():
    assert ops_of("lock tempo at 100 bpm") == [(OpType.SET, "tempo_bpm", 100, Priority.LOCKED)]


def test_flexible_tempo_without_lock_word():
    assert ops_of("go to 84 bpm") == [(OpType.SET, "tempo_bpm", 84, Priority.PREFERENCE)]


def test_mood():
    assert ops_of("Make it more nostalgic") == [
        (OpType.SET, "mood", "nostalgic", Priority.PREFERENCE)
    ]


def test_multiword_instrument_longest_match():
    assert ops_of("add electronic percussion") == [
        (OpType.ADD_INSTRUMENT, None, "electronic percussion", Priority.PREFERENCE)
    ]


@pytest.mark.parametrize(
    "text", ["remove strings", "no strings", "without the strings", "drop the strings"]
)
def test_removal_phrasings(text):
    assert ops_of(text) == [(OpType.REMOVE_INSTRUMENT, None, "strings", Priority.PREFERENCE)]


def test_synonym_normalizes():
    assert ops_of("add a drum machine")[0][2] == "electronic percussion"


@pytest.mark.parametrize(
    ("text", "op", "key"),
    [
        ("unlock tempo", OpType.UNLOCK, "tempo_bpm"),
        ("release the mood", OpType.RELEASE, "mood"),
        ("forget the mood", OpType.RELEASE, "mood"),
        ("any tempo is fine", OpType.RELEASE, "tempo_bpm"),
    ],
)
def test_unlock_release(text, op, key):
    assert ops_of(text) == [(op, key, None, Priority.PREFERENCE)]


def test_forced_tempo_change():
    p = parser.parse("change tempo to 120 anyway")
    assert p.operations[0].force is True and p.operations[0].value == 120


def test_key():
    assert ops_of("put it in F# minor") == [(OpType.SET, "key", "f# minor", Priority.PREFERENCE)]


@pytest.mark.parametrize("text", ["keep everything", "same again please"])
def test_noop(text):
    assert ops_of(text) == [(OpType.NOOP, None, None, Priority.PREFERENCE)]


@pytest.mark.parametrize(
    "text",
    ["", "   ", "make it faster", "make it sound like the 1920s", "strings", "set 1000 bpm"],
)
def test_ambiguous_or_unsupported_requests_need_clarification(text):
    p = parser.parse(text)
    assert p.clarification
    assert p.operations == ()


def test_end_to_end_parsed_trajectory_with_removal_and_override():
    state = new_state("s", "orig", "h")
    requests = [
        "Add strings, keep the original melody, around 100 BPM",
        "Make it nostalgic",
        "Add electronic percussion",
        "Remove the strings",
        "go to 84 bpm",
    ]
    for text in requests:
        outcome = apply_patch(state, parser.parse(text))
        assert outcome.status == APPLIED, (text, outcome.message)
        state = outcome.state
    active = state.active()
    assert active["instrument:strings"].value == EXCLUDE
    assert active["instrument:electronic percussion"].value == INCLUDE
    assert active["tempo_bpm"].value == 84
    assert active["melody"].value is True
    assert active["mood"].value == "nostalgic"


def test_parsed_locked_conflict_blocks_generation():
    state = apply_patch(new_state("s", "o", "h"), parser.parse("lock tempo at 100 bpm")).state
    out = apply_patch(state, parser.parse("go to 120 bpm"))
    assert out.status == CLARIFICATION and not out.should_generate


# ---- structured input -------------------------------------------------------


def test_structured_valid():
    p = parse_structured(
        '{"request_text": "add strings", "operations": ['
        '{"op": "add_instrument", "value": " Strings "},'
        ' {"op": "set", "key": "tempo_bpm", "value": 100, "priority": "locked"}]}'
    )
    assert p.operations[0].value == "strings"
    assert p.operations[1].priority is Priority.LOCKED
    assert apply_patch(new_state("s", "o", "h"), p).status == APPLIED


@pytest.mark.parametrize(
    "bad",
    [
        "{not json",
        "[]",
        '{"operations": []}',
        '{"operations": [{"op": "explode"}]}',
        '{"operations": [{"op": "set", "key": "mood", "value": "x", "path": "/etc"}]}',
        '{"operations": [{"op": "add_instrument", "value": "rm -rf /;"}]}',
        '{"operations": [{"op": "set", "key": "mood", "value": "sad", "force": "yes"}]}',
        '{"operations": [{"op": "noop"}], "shell": "ls"}',
    ],
)
def test_structured_rejects_malformed(bad):
    with pytest.raises(ValidationError):
        parse_structured(bad)


def test_keep_in_same_clause_locks_tempo():
    ops = ops_of("keep the original melody at 100 BPM")
    assert (OpType.SET, "tempo_bpm", 100, Priority.LOCKED) in ops
