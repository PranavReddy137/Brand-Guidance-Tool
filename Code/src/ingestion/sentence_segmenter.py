"""Sentence segmentation (Regex + spaCy).

Pipeline stage 2 of the cascading-filter architecture (see ``MVP/README.md``).
Takes a raw multi-sentence draft and splits it into an ordered list of
``Sentence`` objects. Every downstream filter (topic, tone, rule) and the
aggregation gate consume this output, so segmentation defines the input
contract for the rest of the pipeline.

Approach — a combination of regex and spaCy, as specified in the MVP design:

1. **Regex pre-processing** normalises the messy structure real advocacy
   drafts arrive in (Windows/again line endings, ``________`` section
   separators, bullet glyphs, runs of blank lines) and unwraps hard-wrapped
   lines inside a paragraph so a single sentence broken across several lines
   is not mistaken for several sentences.
2. **spaCy sentence-boundary detection** then splits each cleaned block into
   linguistically accurate sentences, correctly handling abbreviations
   ("U.S.", "Dr."), decimals and initials that a naive ``.``/``?``/``!`` regex
   split would break on.

The spaCy model ``en_core_web_sm`` is used when available (per the MVP tech
stack). If it is not installed we fall back to spaCy's rule-based
``sentencizer`` on a blank English pipeline, which needs no model download so
the module and its tests still run in a bare environment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Sentence:
    """A single segmented sentence.

    Attributes:
        index: 0-based position of the sentence within the draft. Downstream
            stages (and the aggregation gate) use this as the stable id when
            reporting which sentences were flagged.
        text: The cleaned sentence text.
    """

    index: int
    text: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


# --- Regex pre-processing patterns -------------------------------------------

# A line consisting only of separator characters, e.g. "________________".
_SEPARATOR_LINE = re.compile(r"^[\s_\-=*]+$")
# Leading bullet glyph / list marker at the start of a line ("• ", "- ", "1. ").
_BULLET_PREFIX = re.compile(r"^\s*(?:[•‣◦⁃∙*\-]|\d+[.)])\s+")
# 3+ consecutive newlines collapse to a paragraph break (two newlines).
_MULTI_BLANK = re.compile(r"\n{3,}")
# A "block" boundary: one or more blank lines.
_BLOCK_SPLIT = re.compile(r"\n\s*\n")
# A single newline inside a block = hard wrap, join with a space.
_HARD_WRAP = re.compile(r"\n")
# Collapse runs of whitespace.
_WS_RUN = re.compile(r"\s+")


class SentenceSegmenter:
    """Split raw draft text into an ordered list of :class:`Sentence`.

    The segmenter is stateful only in that it lazily loads (and caches) a spaCy
    pipeline on first use, so construct it once and reuse it across drafts.
    """

    def __init__(self, spacy_model: str = "en_core_web_sm", min_chars: int = 1) -> None:
        """Args:
        spacy_model: Preferred spaCy model. Falls back to a blank pipeline
            with a ``sentencizer`` if the model is not installed.
        min_chars: Sentences shorter than this (after stripping) are dropped.
            Guards against empty fragments left over from headers/bullets.
        """
        self._model_name = spacy_model
        self._min_chars = min_chars
        self._nlp = None  # lazily initialised

    # -- public API -----------------------------------------------------------

    def segment(self, text: Optional[str]) -> List[Sentence]:
        """Segment ``text`` into an ordered list of :class:`Sentence`.

        Returns an empty list for ``None``/empty/whitespace-only input.
        """
        if not text or not text.strip():
            return []

        cleaned = self._preprocess(text)
        nlp = self._get_nlp()

        sentences: List[Sentence] = []
        for block in self._split_blocks(cleaned):
            doc = nlp(block)
            for span in doc.sents:
                candidate = _normalise_ws(span.text)
                if self._is_meaningful(candidate):
                    sentences.append(Sentence(index=len(sentences), text=candidate))
        return sentences

    def segment_to_strings(self, text: Optional[str]) -> List[str]:
        """Convenience wrapper returning just the sentence strings."""
        return [s.text for s in self.segment(text)]

    # -- internals ------------------------------------------------------------

    def _preprocess(self, text: str) -> str:
        """Regex clean-up before spaCy sees the text.

        Works line by line so structural markers become block boundaries:
        separator lines and bullet items are turned into their own blocks. This
        matters because advocacy drafts list distinct points as bullets that
        frequently lack terminal punctuation — joined into one block, spaCy
        would merge them into a single run-on "sentence".
        """
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Strip byte-order mark and zero-width chars that leak in from copied
        # documents (e.g. a BOM at the very start of an uploaded .txt/.docx).
        text = text.replace("﻿", "").replace("​", "")

        out_lines: List[str] = []
        for line in text.split("\n"):
            stripped = line.strip()
            # Separator-only line ("____", "----") -> a block break.
            if stripped and _SEPARATOR_LINE.match(stripped):
                out_lines.append("")
                continue
            # Bullet/list item -> its own block: blank line before, marker
            # stripped, so "• Fund programs" becomes a standalone segment.
            match = _BULLET_PREFIX.match(line)
            if match:
                out_lines.append("")
                out_lines.append(line[match.end():].rstrip())
                continue
            out_lines.append(line.rstrip())

        text = "\n".join(out_lines)
        text = _MULTI_BLANK.sub("\n\n", text)
        return text.strip()

    def _split_blocks(self, text: str) -> List[str]:
        """Split into paragraph blocks, unwrapping hard-wrapped lines.

        Blank lines delimit blocks (paragraphs, headers, list items). Within a
        block a lone newline is a hard wrap and is joined with a space so a
        sentence spanning several physical lines stays intact.
        """
        blocks: List[str] = []
        for raw_block in _BLOCK_SPLIT.split(text):
            joined = _HARD_WRAP.sub(" ", raw_block)
            joined = _normalise_ws(joined)
            if joined:
                blocks.append(joined)
        return blocks

    def _is_meaningful(self, sentence: str) -> bool:
        """Filter out empty fragments and pure punctuation/number noise."""
        if len(sentence) < self._min_chars:
            return False
        # Must contain at least one word character to be a real sentence.
        return bool(re.search(r"\w", sentence))

    def _get_nlp(self):
        """Lazily load and cache the spaCy pipeline (model or fallback)."""
        if self._nlp is not None:
            return self._nlp

        try:
            import spacy
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise ImportError(
                "spaCy is required for sentence segmentation. Install it with "
                "`pip install spacy` and download the model with "
                "`python -m spacy download en_core_web_sm`."
            ) from exc

        try:
            nlp = spacy.load(self._model_name, disable=["ner", "lemmatizer"])
        except (OSError, IOError):
            # Model not downloaded — fall back to a rule-based sentencizer that
            # needs no model files, so the pipeline still runs.
            nlp = spacy.blank("en")
            if "sentencizer" not in nlp.pipe_names:
                nlp.add_pipe("sentencizer")
        else:
            # Parser-based models already produce sentence boundaries; make sure
            # a sentencizer exists if the parser was somehow disabled.
            if "parser" not in nlp.pipe_names and "senter" not in nlp.pipe_names:
                if "sentencizer" not in nlp.pipe_names:
                    nlp.add_pipe("sentencizer")

        self._nlp = nlp
        return nlp


def _normalise_ws(text: str) -> str:
    """Collapse internal whitespace runs to single spaces and strip ends."""
    return _WS_RUN.sub(" ", text).strip()


# Module-level convenience: a shared default segmenter for simple callers.
_DEFAULT_SEGMENTER: Optional[SentenceSegmenter] = None


def segment_text(text: Optional[str]) -> List[Sentence]:
    """Segment ``text`` with a shared default :class:`SentenceSegmenter`.

    Convenient for one-off calls and other pipeline stages that just want the
    sentences without managing a segmenter instance.
    """
    global _DEFAULT_SEGMENTER
    if _DEFAULT_SEGMENTER is None:
        _DEFAULT_SEGMENTER = SentenceSegmenter()
    return _DEFAULT_SEGMENTER.segment(text)
