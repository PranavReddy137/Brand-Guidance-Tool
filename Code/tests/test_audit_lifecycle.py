"""Focused deterministic audit tests. Ollama calls use a fake client."""

import json
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

import LLMScript
import local_engine
from src.aggregation.aggregator import FilterResult
from src.config import PROFILE_ID
from src.filters import context_filter
from src.filters.rule_filter import RuleFilter


class Check:
    def __init__(self, name, failures):
        self.name = name
        self.failures = failures
        self.seen = []

    def analyze(self, text):
        self.seen.append(text)
        if self.failures.get(text) == "error":
            raise TypeError("Private error information")
        failed = text in self.failures
        return FilterResult(self.name, failed, f"{self.name} violation" if failed else "")


class OllamaStub:
    def __init__(self):
        self.responses = []
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if not isinstance(response, str):
            response = json.dumps(response)
        return SimpleNamespace(done=True, done_reason="stop", message=SimpleNamespace(content=response))


def candidate(text, feedback="A courteous rewrite."):
    return {"corrected_sentence": text, "educational_feedback": feedback}


@pytest.fixture
def audit(monkeypatch):
    checks = {name: Check(name, {}) for name in ("rule", "context", "tone")}
    monkeypatch.setattr(local_engine, "RuleFilter", lambda profile: checks["rule"])
    monkeypatch.setattr(local_engine, "ContextFilter", lambda profile: checks["context"])
    monkeypatch.setattr(local_engine, "ToneFilter", lambda: checks["tone"])
    client = OllamaStub()
    monkeypatch.setattr(LLMScript, "_local_client", lambda host: client)
    return checks, client


def test_passed_input_bypasses_ollama(audit):
    checks, client = audit
    original = "  Please return the drill.  "
    result = local_engine.run_isolated_compliance_audit(original, PROFILE_ID)
    assert result["original_text"] == original
    assert result["status"] == "passed"
    assert result["metrics"]["llm"]["attempted"] == 0
    assert client.calls == []
    assert all(check.seen == ["Please return the drill."] for check in checks.values())


def test_verified_candidate_is_retained_and_serialization_does_not_call_model(audit, monkeypatch):
    checks, client = audit
    checks["rule"].failures["Return the drill ASAP."] = "flag"
    client.responses = [candidate("Please return the drill.")]
    original_aggregate = local_engine.aggregate
    evaluated = []

    def capture(evaluations):
        evaluated.extend(evaluations)
        return original_aggregate(evaluations)

    monkeypatch.setattr(local_engine, "aggregate", capture)
    result = local_engine.run_isolated_compliance_audit("Return the drill ASAP.", PROFILE_ID)
    assert len(client.calls) == 1
    repeated_projection = original_aggregate(evaluated).to_ui_payload(evaluated)
    assert len(client.calls) == 1
    row = result["sentences_list"][0]
    assert repeated_projection["sentences_list"][0] == row
    assert row["initial_status"] == "failed"
    assert row["final_validation_status"] == "passed"
    assert row["correction_status"] == "verified"
    assert row["corrected_sentence"] == row["final_candidate"] == "Please return the drill."
    assert row["final_candidate_checks"] == row["attempts"][0]["checks"]
    assert {check["status"] for check in row["final_candidate_checks"]} == {"passed"}
    assert all(check.seen[-1] == row["corrected_sentence"] for check in checks.values())
    assert result["metrics"]["llm"]["successful"] == 1


@pytest.mark.parametrize("failed_check", ["context", "tone", "rule"])
def test_every_check_can_reject_a_candidate_and_guide_a_retry(audit, failed_check):
    checks, client = audit
    checks["rule"].failures["Return the drill ASAP."] = "flag"
    checks[failed_check].failures["Kindly return the drill."] = "flag"
    client.responses = [candidate("Kindly return the drill."), candidate("Please return the drill.")]
    result = local_engine.run_isolated_compliance_audit("Return the drill ASAP.", PROFILE_ID)
    row = result["sentences_list"][0]
    failed = [item["filter_name"] for item in row["attempts"][0]["checks"] if item["status"] == "failed"]
    assert failed == [failed_check]
    assert row["corrected_sentence"] == "Please return the drill."
    assert all(len(check.seen) == 3 for check in checks.values())
    retry_prompt = json.loads(client.calls[1]["messages"][-1]["content"])
    assert f"{failed_check} violation" in retry_prompt["violations"]
    assert retry_prompt["original_draft"] == "Return the drill ASAP."
    assert result["metrics"]["llm"]["retries"] == 1


def test_exhaustion_retains_unverified_candidate_without_displaying_it(audit):
    checks, client = audit
    for sentence in ("Return it ASAP.", "Bring it back ASAP.", "Please return it ASAP."):
        checks["rule"].failures[sentence] = "flag"
    client.responses = [candidate("Bring it back ASAP."), candidate("Please return it ASAP.")]
    result = local_engine.run_isolated_compliance_audit("Return it ASAP.", PROFILE_ID, max_attempts=2)
    row = result["sentences_list"][0]
    assert row["correction_status"] == "exhausted"
    assert row["final_validation_status"] == "failed"
    assert row["final_candidate"] == "Please return it ASAP."
    assert row["corrected_sentence"] is None
    assert len(client.calls) == result["metrics"]["llm"]["attempted"] == 2
    assert result["metrics"]["llm"]["successful"] == 2
    assert result["metrics"]["llm"]["retries"] == 1


@pytest.mark.parametrize("output", [
    "not JSON", "null", {"corrected_sentence": "Please return it."},
    candidate(""), candidate(4), candidate("Return it ASAP."),
    candidate("Please return it. Please leave the workshop."),
])
def test_malformed_or_unusable_responses_count_as_failed_calls(audit, output):
    checks, client = audit
    checks["rule"].failures["Return it ASAP."] = "flag"
    client.responses = ["null" if output is None else output]
    result = local_engine.run_isolated_compliance_audit("Return it ASAP.", PROFILE_ID, max_attempts=1)
    row = result["sentences_list"][0]
    assert row["attempts"][0]["generation"]["status"] == "invalid"
    assert row["attempts"][0]["verification_status"] == "not_run"
    assert row["corrected_sentence"] is None
    assert row["correction_status"] == "exhausted"
    assert result["metrics"]["llm"]["failed"] == 1
    assert all(len(check.seen) == 1 for check in checks.values())


@pytest.mark.parametrize(("failure", "status"), [
    (ConnectionError("technical details"), "unavailable"),
    (httpx.ReadTimeout("technical details"), "timeout"),
    (RuntimeError("technical details"), "failed"),
])
def test_service_failure_is_explicit_and_not_retried(audit, failure, status):
    checks, client = audit
    checks["rule"].failures["Return it ASAP."] = "flag"
    client.responses = [failure]
    result = local_engine.run_isolated_compliance_audit("Return it ASAP.", PROFILE_ID)
    row = result["sentences_list"][0]
    assert row["correction_status"] == status
    assert row["corrected_sentence"] is None
    assert result["metrics"]["llm"]["attempted"] == result["metrics"]["llm"]["failed"] == 1
    assert result["metrics"]["llm"]["retries"] == 0
    assert "technical details" not in json.dumps(result)


def test_tone_error_during_candidate_validation_blocks_verification(audit):
    checks, client = audit
    checks["rule"].failures["Return it ASAP."] = "flag"
    checks["tone"].failures["Please return it."] = "error"
    client.responses = [candidate("Please return it.")]
    result = local_engine.run_isolated_compliance_audit("Return it ASAP.", PROFILE_ID)
    row = result["sentences_list"][0]
    assert result["status"] == row["final_validation_status"] == "unavailable"
    assert row["corrected_sentence"] is None
    assert row["final_candidate"] == "Please return it."
    assert {r["filter_name"]: r["status"] for r in row["final_candidate_checks"]} == {
        "rule": "passed", "context": "passed", "tone": "unavailable", "claims": "passed",
    }
    assert len(client.calls) == 1
    assert "Private error information" not in json.dumps(result)


def test_initial_tone_exception_does_not_pass_or_call_llm(audit):
    checks, client = audit
    checks["tone"].failures["Please return it today."] = "error"
    result = local_engine.run_isolated_compliance_audit("Please return it today.", PROFILE_ID)
    assert result["status"] == "unavailable"
    assert result["sentences_list"][0]["correction_status"] == "blocked"
    assert client.calls == []


@pytest.mark.parametrize("fault", ["missing_vectors", "bad_dimensions", "bad_metadata", "missing_model"])
def test_reference_and_model_failures_block_verified_compliance(audit, monkeypatch, tmp_path, fault):
    profile_vectors = tmp_path / f"{PROFILE_ID}_vectors.npy"
    profile_metadata = tmp_path / f"{PROFILE_ID}_metadata.json"
    if fault != "missing_vectors":
        np.save(profile_vectors, np.ones((1, 72 if fault == "bad_dimensions" else 384), dtype=np.float32))
    metadata = [{"original_index": 0, "source_document": "example.txt", "text": "Synthetic example."}]
    profile_metadata.write_text(json.dumps([{}] if fault == "bad_metadata" else metadata))

    loads = []

    def missing_model():
        loads.append(True)
        raise OSError("Model file missing.")

    monkeypatch.setattr(context_filter, "load_embedding_model", missing_model)
    monkeypatch.setattr(local_engine, "ContextFilter",
                        lambda profile: context_filter.ContextFilter(profile, tmp_path))
    result = local_engine.run_isolated_compliance_audit("Return the drill.", PROFILE_ID)
    assert result["status"] == "unavailable"
    assert not audit[1].calls
    check = next(r for r in result["sentences_list"][0]["checks"] if r["filter_name"] == "context")
    assert check["status"] == "unavailable"
    assert loads == ([True] if fault == "missing_model" else [])


@pytest.mark.parametrize("rules", [None, "{}", "{", "{\"cedar-tool-library\":[42]}"])
def test_missing_or_invalid_rules_cannot_silently_pass(audit, monkeypatch, tmp_path, rules):
    path = tmp_path / "rules.json"
    if rules is not None:
        path.write_text(rules)
    monkeypatch.setattr(local_engine, "RuleFilter", lambda profile: RuleFilter(profile, path))
    result = local_engine.run_isolated_compliance_audit("Return the drill.", PROFILE_ID)
    assert result["status"] == "unavailable"
    assert not audit[1].calls
    assert result["sentences_list"][0]["checks"][0]["status"] == "unavailable"


def test_explicitly_empty_rules_are_visible_and_pass(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({PROFILE_ID: []}))
    result = RuleFilter(PROFILE_ID, path).analyze("Return the drill ASAP.")
    assert result.status == "passed"
    assert result.details == {"rule_count": 0, "matched_phrases": []}


def test_authored_rule_is_case_insensitive():
    result = RuleFilter(PROFILE_ID).analyze("Please return the drill asap.")
    assert result.status == "failed"
    assert result.details["matched_phrases"] == ["asap"]


def test_invalid_profile_does_not_start_checks(audit):
    result = local_engine.run_isolated_compliance_audit("Return the drill.", "missing-profile")
    assert result["status"] == "invalid"
    assert result["metrics"]["llm"]["attempted"] == 0
    assert all(not check.seen for check in audit[0].values())


def test_remote_ollama_endpoint_is_rejected_without_an_invocation(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "https://adapter.example")
    result = LLMScript.correct_single_sentence("Return the drill.", "Test rule.", PROFILE_ID)
    assert result.status == "unavailable"
    assert not result.invoked


def test_gradio_escapes_dynamic_output_and_does_not_log_raw_text(audit, monkeypatch, tmp_path):
    import ui_app

    checks, client = audit
    text = "Return the <em>drill</em> ASAP."
    checks["rule"].failures[text] = "flag"
    client.responses = [candidate("Please return the <u>drill</u>.", "<b>Helpful</b>")]
    monkeypatch.chdir(tmp_path)
    _, detail, _, trace = ui_app.local_analyze_compliance(text, PROFILE_ID)
    result = detail["value"]
    assert "Suggestion for review" in result
    assert trace["sentences_list"][0]["correction_status"] == "verified"
    assert "&lt;em&gt;drill&lt;/em&gt;" in result
    assert "Please return the &lt;u&gt;drill&lt;/u&gt;." in result
    assert "&lt;b&gt;Helpful&lt;/b&gt;" in result
    assert "<em>" not in result and "<u>" not in result and "<b>" not in result
    assert not list(tmp_path.iterdir())


def test_gradio_suppresses_unexpected_exception_content(monkeypatch):
    import ui_app

    def fail(*args):
        raise RuntimeError("<b>private</b>")

    monkeypatch.setattr(ui_app, "run_isolated_compliance_audit", fail)
    status, _, _, trace = ui_app.local_analyze_compliance("Return the drill.", PROFILE_ID)
    assert "The audit could not complete." in status["value"]
    assert trace is None


@pytest.mark.parametrize(("source", "rewrite", "category"), [
    ("Return the drill by Friday.", "Return the drill by Friday as stated in our policies.",
     "policies, commitments, or restrictions"),
    ("Return the drill by Friday.", "Return the drill by Friday as stated in our loan agreement.",
     "policies, commitments, or restrictions"),
    ("Return two drills and 3 saws.", "Return 3 drills and two saws.", "quantities"),
    ("Return the drill by Friday.", "Return the drill after Friday.", "dates or deadlines"),
    ("We will lend a drill.", "We may lend a drill.", "policies, commitments, or restrictions"),
    ("We will lend a drill.", "We will replace a drill.", "policies, commitments, or restrictions"),
    ("We will not lend a drill.", "We will not replace a drill.", "policies, commitments, or restrictions"),
    ("Contact Riley at Cedar Tool Library.", "Contact Morgan at Cedar Tool Library.", "names or identifiers"),
    ("Riley returned the drill.", "Morgan returned the drill.", "names or identifiers"),
    ("Members may borrow a drill.", "Only members may borrow a drill.",
     "policies, commitments, or restrictions"),
    ("The deposit is $5.", "The deposit is €5.", "monetary amounts"),
])
def test_claim_guard_routes_protected_changes_to_review(source, rewrite, category):
    from src.filters.claim_guard import check_claims

    result = check_claims(source, rewrite)
    assert result.status == "failed"
    assert category in result.details["changes"]


@pytest.mark.parametrize(("source", "rewrite"), [
    ("Return two drills by Friday.", "Please bring 2 drills back no later than Friday."),
    ("Riley will lend 3 drills to members only.", "Riley will lend 3 drills only to members."),
    ("Contact Riley at Cedar Tool Library ASAP.", "Please contact Riley at Cedar Tool Library as soon as possible."),
])
def test_claim_guard_allows_legitimate_rewrites(source, rewrite):
    from src.filters.claim_guard import check_claims

    assert check_claims(source, rewrite).status == "passed"


def test_unverified_claim_change_never_reaches_the_verified_output(audit):
    checks, client = audit
    source = "Return the drill by Friday ASAP."
    rewrite = "Return the drill by Friday as stated in our policies."
    checks["rule"].failures[source] = "flag"
    client.responses = [candidate(rewrite)]
    report = local_engine.run_isolated_compliance_audit(source, PROFILE_ID)
    row = report["sentences_list"][0]
    assert row["correction_status"] == "review"
    assert row["final_candidate"] == rewrite
    assert row["corrected_sentence"] is None
    assert row["final_candidate_checks"][-1]["status"] == "failed"
    assert report["metrics"]["llm"]["attempted"] == 1


def test_unchanged_reply_gets_retry_feedback_and_model_may_decline(audit):
    checks, client = audit
    text = "The aquarium opens Friday."
    checks["context"].failures[text] = "flag"
    client.responses = [candidate(text), candidate(None, "There is no in-scope rewrite.")]
    report = local_engine.run_isolated_compliance_audit(text, PROFILE_ID)
    row = report["sentences_list"][0]
    assert row["correction_status"] == "declined"
    assert row["corrected_sentence"] is None
    assert row["attempts"][0]["generation"]["failure_category"] == "unchanged_candidate"
    assert row["attempts"][1]["generation"]["status"] == "declined"
    assert "retry_feedback" in json.loads(client.calls[1]["messages"][-1]["content"])
    assert report["metrics"]["llm"]["attempted"] == 2
    assert report["metrics"]["llm"]["retries"] == 1


def test_incomplete_reply_consumes_one_invocation(monkeypatch):
    class Client:
        def chat(self, **kwargs):
            return SimpleNamespace(done=True, done_reason="length", message=SimpleNamespace(content="{}"))

    monkeypatch.setattr(LLMScript, "_local_client", lambda host: Client())
    result = LLMScript.correct_single_sentence("Return the drill.", "Check phrasing.", PROFILE_ID)
    assert result.status == "invalid"
    assert result.invoked and result.failure_category == "incomplete_response"


def test_missing_ollama_model_is_unavailable(audit):
    from ollama import ResponseError

    checks, client = audit
    checks["rule"].failures["Return it ASAP."] = "flag"
    client.responses = [ResponseError("private model path", 404)]
    result = local_engine.run_isolated_compliance_audit("Return it ASAP.", PROFILE_ID)
    assert result["sentences_list"][0]["correction_status"] == "unavailable"
    assert result["metrics"]["llm"]["attempted"] == 1
    assert "private model path" not in json.dumps(result)


@pytest.mark.parametrize(("text", "rule_fires"), [
    ("You are a useless fool who cannot return borrowed tools.", True),
    ("You're a total idiot.", True),
    ("You are welcome to return your tools.", False),
    ("You are not an idiot.", False),
    ("The workshop guide quotes “you are an idiot” as an example of what to avoid.", False),
])
def test_direct_insult_rule_keeps_model_scores_and_skips_quoted_language(monkeypatch, text, rule_fires):
    from src.filters import tone_filter

    labels = list(tone_filter.TONE_LABELS.values())
    monkeypatch.setattr(tone_filter, "_load_classifier",
                        lambda: lambda *args, **kwargs: {"labels": labels, "scores": [0.21, 0.79]})
    result = tone_filter.ToneFilter().analyze(text)
    assert result.flagged is rule_fires
    assert result.details["direct_insult_rule"] is rule_fires
    assert result.details["unconstructive_score"] == 0.21


def test_concurrent_audits_keep_payloads_retries_and_counts_separate(audit, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    checks, _ = audit
    first, second = "Return the drill ASAP.", "Return the saw ASAP."
    checks["rule"].failures.update({first: "flag", second: "flag"})
    both_started = Barrier(2, timeout=5)

    class Client:
        def chat(self, **kwargs):
            payload = json.loads(kwargs["messages"][-1]["content"])
            if "retry_feedback" not in payload:
                both_started.wait()
            if payload["draft"] == second:
                response = json.dumps(candidate(None))
            elif "retry_feedback" not in payload:
                response = "bad JSON"
            else:
                response = json.dumps(candidate("Please return the drill."))
            return SimpleNamespace(done=True, done_reason="stop", message=SimpleNamespace(content=response))

    monkeypatch.setattr(LLMScript, "_local_client", lambda host: Client())

    def run(draft):
        return local_engine.run_isolated_compliance_audit(draft, PROFILE_ID)

    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = pool.map(run, [first, second])
    assert one["sentences_list"][0]["corrected_sentence"] == "Please return the drill."
    assert (one["metrics"]["llm"]["attempted"], one["metrics"]["llm"]["retries"]) == (2, 1)
    assert two["sentences_list"][0]["correction_status"] == "declined"
    assert (two["metrics"]["llm"]["attempted"], two["metrics"]["llm"]["retries"]) == (1, 0)
    assert (one["original_text"], two["original_text"]) == (first, second)


@pytest.mark.parametrize("profile", [None, [], 27, "  ", "cedar-tool-library/other"])
def test_invalid_profile_configuration_values_fail_preflight(audit, profile):
    result = local_engine.run_isolated_compliance_audit("Return the drill.", profile)
    assert result["status"] == "invalid"
    assert result["metrics"]["llm"]["attempted"] == 0
    assert all(not check.seen for check in audit[0].values())


def test_always_call_baseline_invokes_model_on_passed_sentence(audit):
    _, client = audit
    source = "Please return the drill."
    client.responses = [candidate(source)]
    original = local_engine.run_isolated_compliance_audit(source, PROFILE_ID)
    baseline = local_engine.run_isolated_compliance_audit(source, PROFILE_ID, force_generation=True)
    assert original["metrics"]["llm"]["attempted"] == 0
    assert baseline["metrics"]["llm"]["attempted"] == len(client.calls) == 1
    row = baseline["sentences_list"][0]
    assert row["correction_status"] == "unchanged"
    assert row["final_validation_status"] == "passed"
    assert row["corrected_sentence"] is None


def test_always_call_baseline_rechecks_proposed_change(audit):
    checks, client = audit
    source = "Please return the drill."
    client.responses = [candidate("Please bring the drill back.")]
    result = local_engine.run_isolated_compliance_audit(source, PROFILE_ID, force_generation=True)
    assert result["metrics"]["llm"]["attempted"] == 1
    assert result["sentences_list"][0]["corrected_sentence"] == "Please bring the drill back."
    assert all(check.seen == [source, "Please bring the drill back."] for check in checks.values())


def test_always_call_baseline_excludes_unavailable_checks(audit):
    checks, client = audit
    source = "Please return the drill."
    checks["tone"].failures[source] = "error"
    result = local_engine.run_isolated_compliance_audit(source, PROFILE_ID, force_generation=True)
    assert result["status"] == "unavailable"
    assert not client.calls
