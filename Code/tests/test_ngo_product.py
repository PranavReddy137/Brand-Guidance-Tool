"""Product behavior checks with real terminology rules and mocked model filters."""

from types import SimpleNamespace

import pytest

import local_engine
from src.aggregation.aggregator import FilterResult
from src.filters.rule_filter import RuleFilter
from src.ngo_profile import NGO_PROFILE_ID
from ui_app import PRESETS, audit_for_ui, render_audit


@pytest.fixture
def available_filters(monkeypatch):
    for name, factory in (("context", "ContextFilter"), ("tone", "ToneFilter")):
        monkeypatch.setattr(local_engine, factory, lambda *_, name=name: SimpleNamespace(
            analyze=lambda text: FilterResult(name, False)))
    monkeypatch.setattr(local_engine, "correct_single_sentence",
                        lambda *args, **kwargs: pytest.fail("Unexpected Ollama call"))


def test_ngo_mapping_rechecks_and_suggests_without_llm(available_filters):
    text = PRESETS["Organization-specific terminology"]
    banner, cards, _, copy, technical, _ = audit_for_ui(text, NGO_PROFILE_ID)
    result = local_engine.run_isolated_compliance_audit(text, NGO_PROFILE_ID)
    row = result["sentences_list"][0]
    assert result["original_text"] == text
    assert row["corrected_sentence"] == text.replace("disabled people", "differently abled people")
    assert row["attempts"][0]["generation"]["method"] == "terminology"
    assert result["metrics"]["llm"]["attempted"] == 0
    assert "Changes Recommended" in banner["value"]
    assert "<mark>disabled people</mark>" in cards["value"]
    assert "general descriptions" in cards["value"]
    assert "LLM calls" not in cards["value"]
    assert copy["value"] == row["corrected_sentence"]
    assert "LLM calls 0" in technical


@pytest.mark.parametrize("text", [
    "A participant said “I prefer disabled people” in a volunteer feedback session.",
    "The law refers to help for disabled people at the accessible entrance.",
    "I am writing a poem for disabled people.",
])
def test_quoted_or_unrelated_wording_requires_human_review(available_filters, text):
    result = local_engine.run_isolated_compliance_audit(text, NGO_PROFILE_ID)
    banner, cards, _ = render_audit(result)
    assert result["metrics"]["llm"]["attempted"] == 0
    assert all(row["corrected_sentence"] is None for row in result["sentences_list"])
    assert "Review Required" in banner["value"]
    assert "No validated suggestion" in cards["value"]


def test_no_partial_or_repeated_word_matches():
    result = RuleFilter(NGO_PROFILE_ID).analyze("The disabled peoples' archive is in the volunteer office.")
    assert not result.flagged


def test_passing_ngo_result_keeps_primary_view_simple(available_filters):
    text = PRESETS["Draft follows the guidelines"]
    banner, cards, _, copy, technical, _ = audit_for_ui(text, NGO_PROFILE_ID)
    assert "Draft Passed" in banner["value"] and "No changes are suggested" in banner["value"]
    assert not cards["visible"] and not copy["visible"]
    assert "LLM calls 0" in technical


def test_tone_rewrite_cannot_drop_separate_instruction():
    original = "You're an idiot if you miss the access briefing; contact the volunteer coordinator for the session materials."
    check = local_engine._recheck(original, "Please review the materials before the access briefing.", {},
                                  NGO_PROFILE_ID, generated_from=original)[-1]
    assert check.flagged and "separate instruction or statement" in check.details["changes"]
    retained = "Please attend the access briefing; contact the volunteer coordinator for the session materials."
    assert not local_engine._recheck(original, retained, {}, NGO_PROFILE_ID, generated_from=original)[-1].flagged
