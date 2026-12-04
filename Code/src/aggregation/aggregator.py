"""Aggregate filter verdicts and project audit records into an inference-free payload."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class FilterResult:
    filter_name: str
    flagged: bool
    reason: str = ""
    details: dict[str, object] = field(default_factory=dict)
    available: bool = True
    seconds: float = 0.0

    @property
    def status(self) -> str:
        if not self.available:
            return "unavailable"
        return "failed" if self.flagged else "passed"

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "status": self.status}


def validation_status(filters: list[FilterResult]) -> str:
    if not filters or any(not result.available for result in filters):
        return "unavailable"
    return "failed" if any(result.flagged for result in filters) else "passed"


@dataclass(frozen=True)
class CorrectionAttempt:
    generation: dict[str, Any]
    checks: list[FilterResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "generation": dict(self.generation),
            "checks": [result.to_dict() for result in self.checks],
            "verification_status": validation_status(self.checks) if self.checks else "not_run",
        }


@dataclass(frozen=True)
class SentenceEvaluation:
    index: int
    text: str
    filter_results: list[FilterResult] = field(default_factory=list)
    attempts: list[CorrectionAttempt] = field(default_factory=list)
    correction_status: str = "not_required"

    def to_dict(self) -> dict[str, Any]:
        initial_status = validation_status(self.filter_results)
        final_attempt = next((attempt for attempt in reversed(self.attempts) if attempt.checks), None)
        final_checks = final_attempt.checks if final_attempt else []
        final_status = validation_status(final_checks) if final_attempt else initial_status
        final_candidate = final_attempt.generation["candidate"] if final_attempt else None
        verified = self.correction_status == "verified" and final_status == "passed"
        return {
            "index": self.index,
            "text": self.text,
            "initial_status": initial_status,
            "final_validation_status": final_status,
            "is_flagged": any(result.flagged for result in self.filter_results),
            "violation_reasons": [reason_for(result) for result in self.filter_results if result.flagged],
            "checks": [result.to_dict() for result in self.filter_results],
            "attempts": [attempt.to_dict() for attempt in self.attempts],
            "correction_status": self.correction_status,
            "final_candidate": final_candidate,
            "final_candidate_checks": [result.to_dict() for result in final_checks],
            "corrected_sentence": final_candidate if verified else None,
            "educational_feedback": final_attempt.generation["feedback"] if verified else "",
        }


@dataclass(frozen=True)
class FlaggedSentence:
    index: int
    text: str
    triggered_filters: list[str]
    reasons: list[str]
    filter_results: list[FilterResult]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class AggregationResult:
    flagged: list[FlaggedSentence]
    total_sentences: int
    evaluated_sentences: int
    passed_count: int = 0

    @property
    def flagged_count(self) -> int:
        return len(self.flagged)

    def to_ui_payload(self, evaluations: list[SentenceEvaluation]) -> dict[str, Any]:
        sentences = [evaluation.to_dict() for evaluation in evaluations]
        statuses = {row["final_validation_status"] for row in sentences}
        if "unavailable" in statuses:
            status = "unavailable"
        elif "failed" in statuses:
            status = "failed"
        else:
            status = "passed" if sentences else "empty"
        return {
            "status": status,
            "total_sentences": self.total_sentences,
            "flagged_count": self.flagged_count,
            "sentences_list": sentences,
            "flagged_records": [row for row in sentences if row["is_flagged"]],
        }


def reason_for(result: FilterResult) -> str:
    if result.reason:
        return result.reason
    if result.details:
        details = ", ".join(f"{key}={value}" for key, value in result.details.items())
        return f"{result.filter_name} flag ({details})"
    return f"{result.filter_name} flag"


class AggregationGate:
    """Combine the original per-sentence violations with OR logic."""

    def aggregate(self, evaluations: Iterable[SentenceEvaluation]) -> AggregationResult:
        flagged: list[FlaggedSentence] = []
        total = evaluated = passed = 0
        for evaluation in evaluations:
            total += 1
            evaluated += bool(evaluation.filter_results)
            passed += validation_status(evaluation.filter_results) == "passed"
            triggered = [result for result in evaluation.filter_results if result.flagged]
            if triggered:
                flagged.append(FlaggedSentence(
                    evaluation.index, evaluation.text,
                    [result.filter_name for result in triggered],
                    [reason_for(result) for result in triggered], triggered,
                ))
        return AggregationResult(flagged, total, evaluated, passed)


_DEFAULT_GATE = AggregationGate()


def aggregate(evaluations: Iterable[SentenceEvaluation]) -> AggregationResult:
    return _DEFAULT_GATE.aggregate(evaluations)
