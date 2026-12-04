"""Tests for the sentence segmentation stage.

These exercise the regex pre-processing and spaCy boundary detection against
the kind of messy advocacy drafts the tool actually receives (headers, bullet
lists, ``____`` separators, hard-wrapped lines, abbreviations).
"""

import os
import sys

import pytest

# Make ``src`` importable when tests are run from the ``Code`` directory.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.ingestion.sentence_segmenter import (  # noqa: E402
    Sentence,
    SentenceSegmenter,
    segment_text,
)


@pytest.fixture(scope="module")
def segmenter():
    return SentenceSegmenter()


def test_empty_and_none_input_return_empty_list(segmenter):
    assert segmenter.segment(None) == []
    assert segmenter.segment("") == []
    assert segmenter.segment("   \n\t  ") == []


def test_single_sentence(segmenter):
    result = segmenter.segment("We urge Congress to pass this bill.")
    assert len(result) == 1
    assert result[0].text == "We urge Congress to pass this bill."
    assert result[0].index == 0


def test_multiple_sentences_split_and_indexed(segmenter):
    text = "Clean energy lowers costs. It also creates jobs. Vote yes."
    result = segmenter.segment(text)
    assert [s.text for s in result] == [
        "Clean energy lowers costs.",
        "It also creates jobs.",
        "Vote yes.",
    ]
    assert [s.index for s in result] == [0, 1, 2]


def test_indices_are_contiguous_across_blocks(segmenter):
    text = "First point here.\n\nSecond point here.\n\nThird point here."
    result = segmenter.segment(text)
    assert [s.index for s in result] == [0, 1, 2]


def test_abbreviations_are_not_split(segmenter):
    # A naive split on "." would break "U.S." into pieces; spaCy should not.
    text = "The U.S. leads in clean manufacturing. We should keep it that way."
    result = segmenter.segment(text)
    assert len(result) == 2
    assert "U.S." in result[0].text


def test_hard_wrapped_sentence_is_joined(segmenter):
    # A single sentence wrapped across physical lines (no blank line between).
    text = (
        "We urge Congress to reject proposed cuts and fully fund\n"
        "the programs that lower American energy bills."
    )
    result = segmenter.segment(text)
    assert len(result) == 1
    assert "\n" not in result[0].text
    assert "fully fund the programs" in result[0].text


def test_separator_lines_are_removed(segmenter):
    text = "Support the bill now.\n________________\nProtect our forests."
    result = segmenter.segment(text)
    texts = [s.text for s in result]
    assert "Support the bill now." in texts
    assert "Protect our forests." in texts
    # No sentence should be just underscores.
    assert all("____" not in t for t in texts)


def test_bullet_markers_are_stripped(segmenter):
    text = (
        "Our recommendations:\n"
        "• Advance smart permitting reform.\n"
        "• Fund key clean energy programs."
    )
    result = segmenter.segment(text)
    texts = [s.text for s in result]
    assert any(t.startswith("Advance smart permitting") for t in texts)
    assert all(not t.startswith("•") for t in texts)


def test_header_without_terminal_punctuation_is_kept(segmenter):
    text = "Achieve Energy Dominance\n\nWe urge all Members of Congress to act."
    result = segmenter.segment(text)
    texts = [s.text for s in result]
    assert "Achieve Energy Dominance" in texts


def test_byte_order_mark_is_stripped(segmenter):
    # A BOM often prefixes the first line of an uploaded .txt/.docx.
    text = "﻿Advancing Clean Energy for a Safer Climate."
    result = segmenter.segment(text)
    assert result[0].text == "Advancing Clean Energy for a Safer Climate."
    assert "﻿" not in result[0].text


def test_whitespace_is_normalised(segmenter):
    text = "Clean   energy    lowers\tcosts."
    result = segmenter.segment(text)
    assert result[0].text == "Clean energy lowers costs."


def test_segment_to_strings(segmenter):
    text = "One sentence here. Two sentences here."
    assert segmenter.segment_to_strings(text) == [
        "One sentence here.",
        "Two sentences here.",
    ]


def test_sentence_to_dict(segmenter):
    result = segmenter.segment("Vote yes.")
    assert result[0].to_dict() == {"index": 0, "text": "Vote yes."}


def test_module_level_helper():
    result = segment_text("A quick draft. With two sentences.")
    assert len(result) == 2
    assert all(isinstance(s, Sentence) for s in result)


def test_realistic_multiparagraph_draft(segmenter):
    draft = (
        "Advancing Clean Energy for a Safer Climate and Affordable Power\n\n"
        "The rollback of key provisions was a setback for both emissions\n"
        "reductions and affordable energy. These cuts make it harder to meet\n"
        "climate goals.\n\n"
        "Our Policy Recommendations:\n"
        "• Advance Smart Permitting Reform for Energy Projects.\n"
        "• Fund Key Clean Energy Programs.\n"
        "________________\n"
        "We can't afford to wait on climate action."
    )
    result = segmenter.segment(draft)
    texts = [s.text for s in result]
    # Header retained, hard-wrapped sentence joined, bullets stripped, and the
    # separator gone — indices stay contiguous throughout.
    assert "Advancing Clean Energy for a Safer Climate and Affordable Power" in texts
    assert any("setback for both emissions reductions" in t for t in texts)
    assert all("____" not in t for t in texts)
    assert [s.index for s in result] == list(range(len(result)))
