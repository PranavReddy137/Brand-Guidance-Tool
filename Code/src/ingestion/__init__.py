"""Ingestion stage: turn a raw draft into an ordered list of sentences.

``document_parser`` (owned separately) extracts plain text from uploaded
files; ``sentence_segmenter`` splits that text into the ``Sentence`` objects
consumed by every downstream filter.
"""

from .sentence_segmenter import Sentence, SentenceSegmenter, segment_text

__all__ = ["Sentence", "SentenceSegmenter", "segment_text"]
