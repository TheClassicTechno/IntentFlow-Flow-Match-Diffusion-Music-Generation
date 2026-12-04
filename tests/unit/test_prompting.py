"""Tests for arm-specific prompt rendering."""

import pytest

from intentflow.memory import apply_patch, new_state
from intentflow.planner import RuleParser
from intentflow.prompting import PromptMode, PromptTooLongError, describe, render

BASE = "instrumental solo piano piece"
parser = RuleParser()


def build(requests):
    state = new_state("s", "o", "h")
    patches = []
    for text in requests:
        p = parser.parse(text)
        state = apply_patch(state, p).state
        patches.append(p)
    return state, patches


REF = [
    "Add strings, keep the original melody, around 100 BPM",
    "Make it nostalgic",
    "Add electronic percussion",
]


def test_structured_carries_all_active_constraints():
    state, patches = build(REF)
    spec = render(PromptMode.STRUCTURED, BASE, state, patches)
    for phrase in (
        "strings",
        "electronic percussion",
        "nostalgic mood",
        "100 BPM",
        "faithful to the original melody",
    ):
        assert phrase in spec.caption
    assert spec.caption.startswith(BASE)
    assert spec.caption.endswith("Requested change: Add electronic percussion.")


def test_latest_only_is_isolated_from_earlier_turns():
    state, patches = build(REF)
    spec = render(PromptMode.LATEST_ONLY, BASE, state, patches)
    assert "electronic percussion" in spec.caption
    for earlier in ("strings", "nostalgic", "100 BPM", "melody"):
        assert earlier not in spec.caption


def test_structured_does_not_resurrect_removed_or_superseded_values():
    state, patches = build(REF + ["remove the strings", "go to 84 bpm"])
    caption = render(PromptMode.STRUCTURED, BASE, state, patches).caption
    assert "no strings" in caption
    assert "with strings" not in caption and ", strings" not in caption
    assert "84 BPM" in caption and "100 BPM" not in caption


def test_full_history_keeps_conflicts_and_all_requests():
    state, patches = build(REF + ["remove the strings"])
    spec = render(PromptMode.FULL_HISTORY, BASE, state, patches)
    assert "with strings" in spec.caption and "no strings" in spec.caption
    for text in ("Make it nostalgic", "remove the strings"):
        assert text in spec.caption


def test_rendering_is_deterministic():
    state, patches = build(REF)
    for mode in PromptMode:
        assert render(mode, BASE, state, patches) == render(mode, BASE, state, patches)


def test_arms_share_template_on_first_turn():
    state, patches = build(REF[:1])
    captions = {render(m, BASE, state, patches).caption for m in PromptMode}
    assert len(captions) == 1  # identical inputs on turn 1 -> identical prompts


def test_describe_orders_includes_then_attributes_then_absences():
    text = describe(
        [("instrument:strings", "exclude"), ("mood", "calm"), ("instrument:piano", "include")]
    )
    assert text == "with piano, calm mood, no strings"


def test_overlong_caption_raises_instead_of_truncating():
    state, patches = build(REF)
    with pytest.raises(PromptTooLongError):
        render(PromptMode.STRUCTURED, "x" * 600, state, patches)


def test_render_requires_a_patch():
    with pytest.raises(ValueError):
        render(PromptMode.STRUCTURED, BASE, new_state("s", "o", "h"), [])
