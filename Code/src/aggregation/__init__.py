"""Aggregation stage: combine the three filters' verdicts per sentence.

Exposes the aggregation gate that turns per-sentence filter results into the
flagged array escalated to the final LLM stage.
"""

from .aggregator import (
    AggregationGate,
    AggregationResult,
    FilterResult,
    FlaggedSentence,
    SentenceEvaluation,
    aggregate,
)

__all__ = [
    "AggregationGate",
    "AggregationResult",
    "FilterResult",
    "FlaggedSentence",
    "SentenceEvaluation",
    "aggregate",
]
