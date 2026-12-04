"""CPU integration tests for sessions using the deterministic mock generator."""

import json

import pytest

from intentflow.audio_fixtures import render_melody, write_wav
from intentflow.generator import GenerationSettings, MockGenerator
from intentflow.prompting import PromptMode
from intentflow.workflow import Session, SessionError

REQUESTS = [
    "Add strings, keep the original melody, around 100 BPM",
    "Make it nostalgic",
    "Add electronic percussion",
]
BASE = "instrumental solo piano piece"


@pytest.fixture
def original(tmp_path):
    return write_wav(tmp_path / "orig.wav", render_melody(bpm=100)[: 44100 * 4])


def make(tmp_path, original, arm=PromptMode.STRUCTURED, name="s", is_mock=True):
    return Session.create(
        tmp_path / name,
        original,
        BASE,
        arm,
        GenerationSettings(),
        seed_base=1000,
        is_mock=is_mock,
        session_id=name,
    )


def test_three_turn_trajectory_chains_previous_outputs(tmp_path, original):
    gen = MockGenerator()
    session = make(tmp_path, original)
    records = [session.step(r, gen, evaluator=None) for r in REQUESTS]
    assert all(r.generated for r in records)
    # Turn 1 uses the original; later turns use the previous output of the same session.
    assert gen.calls[0].source_path == original
    assert str(gen.calls[1].source_path) == records[0].generation["audio_path"]
    assert str(gen.calls[2].source_path) == records[1].generation["audio_path"]
    assert [c.seed for c in gen.calls] == [1001, 1002, 1003]
    # Every record is on disk and marked as mock.
    for turn in (1, 2, 3):
        rec = json.loads((tmp_path / "s" / f"turn_{turn:02d}" / "record.json").read_text())
        assert rec["generation"]["is_mock"] is True
        assert rec["source_sha256"] and rec["output_sha256"]
    final = session.state.active()
    assert {
        "instrument:strings",
        "melody",
        "tempo_bpm",
        "mood",
        "instrument:electronic percussion",
    } <= set(final)


def test_arms_receive_different_prompts_same_seeds_and_settings(tmp_path, original):
    gens = {arm: MockGenerator() for arm in (PromptMode.LATEST_ONLY, PromptMode.STRUCTURED)}
    for arm, gen in gens.items():
        session = make(tmp_path, original, arm=arm, name=arm.value)
        for r in REQUESTS:
            session.step(r, gen, evaluator=None)
    lo, st = gens[PromptMode.LATEST_ONLY].calls, gens[PromptMode.STRUCTURED].calls
    assert [c.seed for c in lo] == [c.seed for c in st]
    assert all(a.settings == b.settings for a, b in zip(lo, st, strict=True))
    assert lo[0].caption == st[0].caption  # identical on turn 1
    assert "strings" not in lo[2].caption and "strings" in st[2].caption


def test_sessions_are_isolated(tmp_path, original):
    a, b = make(tmp_path, original, name="a"), make(tmp_path, original, name="b")
    a.step("add strings", MockGenerator(), evaluator=None)
    assert b.state.constraints == ()
    assert Session.load(tmp_path / "b").state.constraints == ()


def test_failed_generation_does_not_advance_state_or_chain(tmp_path, original):
    gen = MockGenerator(fail_on_call=2)
    session = make(tmp_path, original)
    r1 = session.step(REQUESTS[0], gen, evaluator=None)
    r2 = session.step(REQUESTS[1], gen, evaluator=None)
    assert r1.generated and not r2.generated
    assert session.state.turn_index == 1
    assert session.state.get("mood") is None
    assert list((tmp_path / "s" / "attempts").glob("turn_02_*.json"))
    # Retrying succeeds and uses turn 1's output as source, not a skipped/failed one.
    r2b = session.step(REQUESTS[1], gen, evaluator=None)
    assert r2b.generated and r2b.source_path == r1.generation["audio_path"]


def test_clarification_does_not_generate(tmp_path, original):
    gen = MockGenerator()
    session = make(tmp_path, original)
    rec = session.step("make it faster", gen, evaluator=None)
    assert rec.outcome_status == "clarification" and not rec.generated
    assert gen.calls == [] and session.state.turn_index == 0


def test_resume_from_disk(tmp_path, original):
    gen = MockGenerator()
    session = make(tmp_path, original)
    session.step(REQUESTS[0], gen, evaluator=None)
    resumed = Session.load(tmp_path / "s")
    assert resumed.state == session.state
    rec = resumed.step(REQUESTS[1], gen, evaluator=None)
    assert rec.turn == 2
    assert str(resumed.current_source()) == rec.generation["audio_path"]


def test_full_history_arm_sees_all_requests(tmp_path, original):
    gen = MockGenerator()
    session = make(tmp_path, original, arm=PromptMode.FULL_HISTORY)
    for r in REQUESTS:
        session.step(r, gen, evaluator=None)
    assert "Make it nostalgic" in gen.calls[2].caption


def test_mock_cannot_be_used_in_real_session(tmp_path, original):
    session = make(tmp_path, original, is_mock=False)
    with pytest.raises(SessionError, match="mismatch"):
        session.step("add strings", MockGenerator(), evaluator=None)


def test_existing_session_dir_not_overwritten(tmp_path, original):
    make(tmp_path, original)
    with pytest.raises(SessionError, match="already exists"):
        make(tmp_path, original)


def test_modified_original_detected(tmp_path, original):
    session = make(tmp_path, original)
    write_wav(original, render_melody(bpm=90)[: 44100 * 4])
    with pytest.raises(SessionError, match="original audio changed"):
        session.step("add strings", MockGenerator(), evaluator=None)


def test_metrics_recorded_with_evaluator(tmp_path, original):
    session = make(tmp_path, original)
    rec = session.step(REQUESTS[0], MockGenerator())
    names = {m["name"] for m in rec.metrics}
    assert {"tempo_bpm", "chroma_similarity", "instrument:strings"} <= names
