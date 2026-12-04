"""Tests for the aggregation gate.

Cover the OR-combination logic, silent pass-through of clean sentences, reason
and detail collection for the LLM stage, order preservation, and the health
counts used by the North Star metric work.

Created using Google Gemini
"""

import os
import sys

# Make ``src`` importable when tests are run from the ``Code`` directory.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.aggregation.aggregator import (  # noqa: E402
    AggregationGate,
    FilterResult,
    FlaggedSentence,
    SentenceEvaluation,
    aggregate,
)


def _clean(name):
    return FilterResult(filter_name=name, flagged=False)


def _flag(name, reason="", **details):
    return FilterResult(filter_name=name, flagged=True, reason=reason, details=details)


def make_gate():
    return AggregationGate()


def test_sentence_clearing_all_filters_passes_silently():
    gate = make_gate()
    evals = [
        SentenceEvaluation(0, "Clean energy lowers costs.",
                           [_clean("topic"), _clean("tone"), _clean("rule")]),
    ]
    result = gate.aggregate(evals)
    assert result.flagged == []
    assert result.flagged_count == 0
    assert result.passed_count == 1
    assert result.total_sentences == 1


def test_single_filter_flag_is_captured():
    gate = make_gate()
    evals = [
        SentenceEvaluation(
            3, "These officials should be ashamed.",
            [
                _clean("topic"),
                _flag("tone", reason="Toxic Tone: anger 0.58", anger=0.58, disgust=0.41),
                _clean("rule"),
            ],
        ),
    ]
    result = gate.aggregate(evals)
    assert result.flagged_count == 1
    fs = result.flagged[0]
    assert isinstance(fs, FlaggedSentence)
    assert fs.index == 3
    assert fs.triggered_filters == ["tone"]
    assert fs.reasons == ["Toxic Tone: anger 0.58"]
    # Underlying scores are preserved for the LLM stage.
    assert fs.filter_results[0].details == {"anger": 0.58, "disgust": 0.41}


def test_multiple_filters_flagging_same_sentence_collect_all_reasons():
    gate = make_gate()
    evals = [
        SentenceEvaluation(
            1, "Off-topic and hostile sentence.",
            [
                _flag("topic", reason="Off-Topic: similarity 0.31 < 0.45", similarity=0.31),
                _flag("tone", reason="Toxic Tone: anger 0.72", anger=0.72),
                _clean("rule"),
            ],
        ),
    ]
    result = gate.aggregate(evals)
    fs = result.flagged[0]
    assert fs.triggered_filters == ["topic", "tone"]
    assert fs.reasons == [
        "Off-Topic: similarity 0.31 < 0.45",
        "Toxic Tone: anger 0.72",
    ]
    assert len(fs.filter_results) == 2


def test_only_flagged_sentences_are_returned_in_order():
    gate = make_gate()
    evals = [
        SentenceEvaluation(0, "Good.", [_clean("topic"), _clean("tone"), _clean("rule")]),
        SentenceEvaluation(1, "Bad topic.", [_flag("topic", reason="off-topic")]),
        SentenceEvaluation(2, "Good.", [_clean("topic"), _clean("tone"), _clean("rule")]),
        SentenceEvaluation(3, "Bad tone.", [_flag("tone", reason="toxic")]),
    ]
    result = gate.aggregate(evals)
    assert [fs.index for fs in result.flagged] == [1, 3]
    assert result.total_sentences == 4
    assert result.passed_count == 2


def test_reason_fallback_from_details_when_reason_missing():
    gate = make_gate()
    evals = [SentenceEvaluation(0, "x", [_flag("topic", similarity=0.2)])]
    result = gate.aggregate(evals)
    assert result.flagged[0].reasons == ["topic flag (similarity=0.2)"]


def test_reason_fallback_bare_when_no_reason_or_details():
    gate = make_gate()
    evals = [SentenceEvaluation(0, "x", [FilterResult("rule", flagged=True)])]
    result = gate.aggregate(evals)
    assert result.flagged[0].reasons == ["rule flag"]


def test_sentence_with_no_filter_results_is_unavailable():
    gate = make_gate()
    evals = [SentenceEvaluation(0, "Never evaluated.", [])]
    result = gate.aggregate(evals)
    assert result.flagged == []
    assert result.total_sentences == 1
    assert result.evaluated_sentences == 0  # coverage gap surfaced
    assert result.passed_count == 0


def test_empty_input():
    gate = make_gate()
    result = gate.aggregate([])
    assert result.flagged == []
    assert result.total_sentences == 0
    assert result.evaluated_sentences == 0
    assert result.passed_count == 0


def test_health_counts_on_mixed_draft():
    gate = make_gate()
    evals = [
        SentenceEvaluation(0, "a", [_clean("topic"), _clean("tone"), _clean("rule")]),
        SentenceEvaluation(1, "b", [_flag("tone", reason="toxic")]),
        SentenceEvaluation(2, "c", [_clean("topic"), _clean("tone"), _clean("rule")]),
        SentenceEvaluation(3, "d", []),  # not evaluated
    ]
    result = gate.aggregate(evals)
    assert result.total_sentences == 4
    assert result.evaluated_sentences == 3
    assert result.flagged_count == 1
    assert result.passed_count == 2


def test_flagged_sentence_to_dict_is_serialisable():
    gate = make_gate()
    evals = [SentenceEvaluation(2, "hi", [_flag("tone", reason="toxic", anger=0.6)])]
    fs = gate.aggregate(evals).flagged[0]
    d = fs.to_dict()
    assert d["index"] == 2
    assert d["text"] == "hi"
    assert d["triggered_filters"] == ["tone"]
    assert d["reasons"] == ["toxic"]
    assert d["filter_results"][0]["details"] == {"anger": 0.6}


def test_module_level_helper_matches_class():
    evals = [SentenceEvaluation(0, "x", [_flag("topic", reason="off-topic")])]
    assert aggregate(evals).flagged_count == 1
