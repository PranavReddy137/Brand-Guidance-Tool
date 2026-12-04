"""Coordinate the original filters, correction attempts and aggregation gate."""

from dataclasses import asdict, replace
from time import perf_counter

from LLMScript import GenerationResult, correct_single_sentence
from src.aggregation.aggregator import (
    CorrectionAttempt, FilterResult, SentenceEvaluation, aggregate, reason_for, validation_status,
)
from src.config import DEFAULT_MAX_ATTEMPTS, MAX_CORRECTION_ATTEMPTS, MAX_TEXT_LENGTH, PROFILE_ID
from src.filters.claim_guard import check_claims
from src.filters.context_filter import ContextFilter
from src.filters.rule_filter import RuleFilter
from src.filters.tone_filter import ToneFilter
from src.ingestion.sentence_segmenter import segment_text
from src.ngo_profile import NGO_PROFILE_ID, apply_terminology, quoted_wording_preserved


def _load_filters(profile):
    filters = {}
    setup_seconds = {}
    for name, factory, args in (
        ("rule", RuleFilter, (profile,)),
        ("context", ContextFilter, (profile,)),
        ("tone", ToneFilter, ()),
    ):
        start = perf_counter()
        try:
            filters[name] = factory(*args)
        except Exception:
            filters[name] = None
        setup_seconds[name] = perf_counter() - start
    return filters, setup_seconds


def _evaluate(text, filters):
    results = []
    for name, checker in filters.items():
        start = perf_counter()
        if checker is None:
            result = FilterResult(name, False, f"{name.title()} check could not load.", available=False)
        else:
            try:
                result = checker.analyze(text)
            except Exception:
                result = FilterResult(name, False, f"{name.title()} check failed to run.", available=False)
        results.append(replace(result, seconds=perf_counter() - start))
    return results


def _recheck(original, candidate, filters, profile, *, generated_from=None):
    checks = _evaluate(candidate, filters)
    start = perf_counter()
    claims = check_claims(original, candidate)
    if profile == NGO_PROFILE_ID:
        changes = list(claims.details["changes"])
        if not quoted_wording_preserved(original, candidate):
            changes.append("quoted wording")
        if generated_from and ";" in generated_from:
            # A separate clause may contain instructions unrelated to the tone fix.
            _, _, trailing_clause = generated_from.partition(";")
            if trailing_clause.strip() and trailing_clause.strip().casefold() not in candidate.casefold():
                changes.append("separate instruction or statement")
        if changes:
            claims = replace(claims, flagged=True, reason="Preserve the original statements and instructions.",
                             details={"changes": changes})
    checks.append(replace(claims, seconds=perf_counter() - start))
    return checks


def _correct(evaluation, filters, profile, max_attempts, force_generation=False):
    status = validation_status(evaluation.filter_results)
    if status == "unavailable" or (status == "passed" and not force_generation):
        return replace(evaluation, correction_status="blocked" if status == "unavailable" else "not_required")

    original_text = evaluation.text
    active_checks = evaluation.filter_results
    active_text = original_text
    attempts = []
    outcome = "exhausted"
    retry_feedback = ""
    if profile == NGO_PROFILE_ID:
        edits = [edit for result in active_checks for edit in result.details.get("terminology_edits", [])]
        if edits:
            if not all(edit["automatic"] for edit in edits):
                return replace(evaluation, correction_status="review")
            candidate = apply_terminology(original_text, edits)
            checks = _recheck(original_text, candidate, filters, profile)
            feedback = " ".join(dict.fromkeys(edit["guideline"] for edit in edits))
            direct = asdict(GenerationResult("succeeded", candidate=candidate, feedback=feedback))
            attempts.append(CorrectionAttempt({**direct, "method": "terminology"}, checks))
            verdict = validation_status(checks)
            if verdict != "failed" or checks[-1].flagged:
                outcome = {"passed": "verified", "unavailable": "unavailable"}.get(verdict, "review")
                return replace(evaluation, attempts=attempts, correction_status=outcome)
            active_text, active_checks = candidate, checks
    for _ in range(max_attempts):
        reasons = " | ".join(reason_for(result) for result in active_checks if result.flagged)
        if not reasons:
            reasons = "Review the wording. Keep the original if no correction is needed."
        generation = correct_single_sentence(
            active_text, reasons, profile, original_text=original_text, retry_feedback=retry_feedback
        )
        if generation.status != "succeeded":
            attempts.append(CorrectionAttempt(asdict(generation)))
            if generation.status == "invalid" and generation.invoked:
                if (
                    status == "passed" and active_text == original_text
                    and generation.failure_category == "unchanged_candidate"
                ):
                    outcome = "unchanged"
                    break
                retry_feedback = generation.reason
                continue
            outcome = generation.status
            break

        candidate_checks = _recheck(original_text, generation.candidate, filters, profile, generated_from=active_text)
        claims = candidate_checks[-1]
        attempts.append(CorrectionAttempt(asdict(generation), candidate_checks))
        verdict = validation_status(candidate_checks)
        if claims.flagged and verdict != "unavailable":
            outcome = "review"
            break
        if verdict != "failed":
            outcome = "verified" if verdict == "passed" else "unavailable"
            break
        active_text, active_checks = generation.candidate, candidate_checks
        retry_feedback = ""
    return replace(evaluation, attempts=attempts, correction_status=outcome)


def _result(evaluations, start, setup=None, *, original_text=None, status=None, reason=""):
    payload = aggregate(evaluations).to_ui_payload(evaluations)
    payload["original_text"] = original_text
    if status:
        payload.update(status=status, reason=reason)
    check_seconds = {}
    attempted = successful = retries = 0
    generation_seconds = 0.0
    for evaluation in evaluations:
        checks = list(evaluation.filter_results)
        invocations = [attempt.generation for attempt in evaluation.attempts if attempt.generation["invoked"]]
        attempted += len(invocations)
        successful += sum(call["status"] == "succeeded" for call in invocations)
        retries += max(0, len(invocations) - 1)
        generation_seconds += sum(call["seconds"] for call in invocations)
        for attempt in evaluation.attempts:
            checks.extend(attempt.checks)
        for result in checks:
            check_seconds[result.filter_name] = check_seconds.get(result.filter_name, 0) + result.seconds
    payload["metrics"] = {
        "llm": {
            "attempted": attempted, "successful": successful, "failed": attempted - successful,
            "retries": retries, "generation_seconds": generation_seconds,
        },
        "filter_setup_seconds": setup or {},
        "filter_seconds": check_seconds,
        "elapsed_seconds": perf_counter() - start,
        "final_validation_status": payload["status"],
    }
    return payload


def run_isolated_compliance_audit(
    raw_text, target_brand, *, max_attempts=DEFAULT_MAX_ATTEMPTS, force_generation=False
):
    """Audit and correct sentences. Force generation only for a comparison run."""
    start = perf_counter()
    if not isinstance(raw_text, str) or len(raw_text) > MAX_TEXT_LENGTH:
        return _result([], start, status="invalid", reason=f"Enter up to {MAX_TEXT_LENGTH} characters of text.")
    profile = target_brand.strip().lower() if isinstance(target_brand, str) else None
    if profile not in {PROFILE_ID, NGO_PROFILE_ID}:
        return _result([], start, original_text=raw_text, status="invalid",
                       reason="Select the active synthetic brand profile.")
    if type(max_attempts) is not int or not 1 <= max_attempts <= MAX_CORRECTION_ATTEMPTS:
        return _result([], start, original_text=raw_text, status="invalid",
                       reason="The correction attempt limit must be between one and four.")
    try:
        sentences = segment_text(raw_text)
    except Exception:
        return _result([], start, original_text=raw_text, status="unavailable",
                       reason="Sentence segmentation is unavailable.")
    if not sentences:
        return _result([], start, original_text=raw_text)

    filters, setup = _load_filters(profile)
    evaluations = [
        _correct(SentenceEvaluation(sentence.index, sentence.text, _evaluate(sentence.text, filters)),
                 filters, profile, max_attempts, force_generation)
        for sentence in sentences
    ]
    return _result(evaluations, start, setup, original_text=raw_text)
