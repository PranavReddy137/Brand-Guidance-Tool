"""HTTP API contract tests using the existing deterministic audit doubles."""

import asyncio
from threading import Event
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

import api
from src.config import PROFILE_ID
from src.ngo_profile import NGO_PROFILE_ID
from test_audit_lifecycle import audit, candidate  # Reuse the existing engine fixture.


@pytest.fixture
def client():
    with TestClient(api.app, base_url="http://127.0.0.1") as local:
        yield local


def draft(text="Please return the drill."):
    return {"text": text, "profile": PROFILE_ID}


def test_liveness_profiles_and_generated_offline_docs(client, monkeypatch):
    monkeypatch.setattr(api, "inspect_readiness", lambda: pytest.fail("Unnecessary model work"))
    assert client.get("/health").json() == {"status": "ok"}
    profiles = client.get("/profiles").json()
    assert [(item["id"], item["synthetic"]) for item in profiles] == [(NGO_PROFILE_ID, True)]
    docs = client.get("/docs")
    assert docs.status_code == 200 and "/openapi.json" in docs.text and "cdn." not in docs.text
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "Brand Guidance Tool"
    assert set(schema["paths"]) == {"/health", "/ready", "/profiles", "/audit"}
    assert "AuditRequest" in schema["components"]["schemas"]
    assert "AuditResponse" in schema["components"]["schemas"]


@pytest.mark.parametrize("model_exists", [True, False])
def test_readiness_reports_exact_local_model_availability(client, audit, monkeypatch, model_exists):
    model_list = SimpleNamespace(models=[SimpleNamespace(model=api.MODEL)] if model_exists else [])
    monkeypatch.setattr(api, "_local_client", lambda _: SimpleNamespace(list=lambda: model_list))
    response = client.get("/ready")
    assert response.status_code == (200 if model_exists else 503)
    outcome = response.json()
    assert outcome["status"] == ("ready" if model_exists else "unavailable")
    assert outcome["checks"]["ollama"] == ("available" if model_exists else "unavailable")
    assert outcome["checks"]["context"] == "available"
    assert not audit[1].calls


@pytest.mark.parametrize("payload", [
    {"text": "Please return the drill.", "profile": "/private/original-profile"},
    draft(""),
    draft("   "),
    draft("x" * (api.MAX_TEXT_LENGTH + 1)),
    draft(123),
    {**draft(), "force_generation": True},
])
def test_invalid_request_rejects_without_echoing_input(client, monkeypatch, payload):
    monkeypatch.setattr(api, "audit_response", lambda _: pytest.fail("Invalid input reached worker"))
    response = client.post("/audit", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "/private/original-profile" not in response.text


def test_body_limit_and_loopback_hosts(client):
    oversized = client.post("/audit", content=b"x" * (api.MAX_BODY_BYTES + 1))
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "body_too_large"
    assert client.get("/health", headers={"Host": "external.example"}).status_code == 400


def test_sentence_count_limit(client, audit):
    response = client.post("/audit", json=draft(
        "Return the drill. Bring the saw. Find the hammer. Close the toolbox. Clean the counter."
    ))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "sentence_limit"
    assert not audit[1].calls


def test_detector_pass_has_zero_calls_and_always_requires_human_review(client, audit):
    text = "  Please return the drill.  "
    response = client.post("/audit", json=draft(text))
    assert response.status_code == 200
    report = api.AuditResponse.model_validate(response.json())
    assert report.processing_status == "completed" and report.validation_status == "passed"
    assert report.original_text == text
    assert report.metrics.llm.attempted == report.metrics.llm.retries == 0
    assert report.metrics.elapsed_seconds > 0
    assert report.human_review_required
    assert report.sentences[0].suggestion is None
    assert not audit[1].calls


def test_verified_candidate_and_retries_match_the_engine(client, audit):
    checks, ollama = audit
    text = "Please return the drill ASAP."
    revision = "Please return the drill as soon as possible."
    checks["rule"].failures[text] = "flag"
    ollama.responses = [candidate(text), candidate(revision)]
    response = client.post("/audit", json=draft(text))
    assert response.status_code == 200
    report = api.AuditResponse.model_validate(response.json())
    assert report.original_text == text
    assert report.human_review_required
    row = report.sentences[0]
    assert row.correction_status == "verified" and row.final_validation_status == "passed"
    assert row.suggestion == row.candidate_for_review == revision
    assert {check.status for check in row.final_candidate_checks} == {"passed"}
    assert row.attempts[0].generation.failure_category == "unchanged_candidate"
    assert report.metrics.llm.attempted == len(ollama.calls) == 2
    assert report.metrics.llm.retries == 1


@pytest.mark.parametrize("outcome", ["review", "exhausted"])
def test_unverified_correction_never_becomes_a_suggestion(client, audit, outcome):
    checks, ollama = audit
    text = "Return the drill ASAP."
    checks["rule"].failures[text] = "flag"
    if outcome == "review":
        revision = "Return the drill according to our policy."
        ollama.responses = [candidate(revision)]
    else:
        revision = None
        ollama.responses = [candidate(text)] * 4
    response = client.post("/audit", json=draft(text))
    assert response.status_code == 200
    report = api.AuditResponse.model_validate(response.json())
    assert report.processing_status == "completed" and report.validation_status == "failed"
    assert report.human_review_required
    assert report.sentences[0].correction_status == outcome
    assert report.sentences[0].candidate_for_review == revision
    assert report.sentences[0].suggestion is None


def test_unavailable_model_retains_partial_results_and_hides_exception(client, audit):
    checks, ollama = audit
    text = "Return the drill ASAP."
    checks["rule"].failures[text] = "flag"
    ollama.responses = [ConnectionError("/private/model-path")]
    response = client.post("/audit", json=draft(text))
    assert response.status_code == 503
    result = api.AuditResponse.model_validate(response.json())
    assert result.processing_status == "unavailable"
    assert result.validation_status == "failed"
    assert result.metrics.llm.attempted == 1
    assert result.sentences[0].suggestion is None
    assert result.error.code == "model_unavailable"
    assert "/private/model-path" not in response.text


def test_unexpected_exception_is_private(client, monkeypatch):
    def fail(_):
        raise RuntimeError("/private/log.txt")
    monkeypatch.setattr(api, "audit_response", fail)
    response = client.post("/audit", json=draft())
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "processing_error"
    assert "/private/log.txt" not in response.text


def test_concurrent_audits_do_not_queue_or_cross_results(monkeypatch, audit):
    entered, release = Event(), Event()
    actual = api.audit_response

    def slow(draft):
        entered.set()
        assert release.wait(5)
        return actual(draft)

    monkeypatch.setattr(api, "audit_response", slow)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app),
                                     base_url="http://127.0.0.1") as client:
            first = asyncio.create_task(client.post("/audit", json=draft()))
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                second = await client.post("/audit", json=draft("Please return the saw."))
                assert second.status_code == 429
                assert second.json()["error"]["code"] == "worker_busy"
                assert (await client.get("/health")).status_code == 200
                assert (await client.get("/ready")).json()["status"] == "busy"
            finally:
                release.set()
            assert (await first).json()["original_text"] == "Please return the drill."
            next_result = await client.post("/audit", json=draft("Please return the saw."))
            assert next_result.json()["original_text"] == "Please return the saw."

    asyncio.run(exercise())


def test_timeout_keeps_worker_slot_until_the_job_exits(monkeypatch, audit):
    release = Event()
    actual = api.audit_response

    def slow(draft):
        assert release.wait(5)
        return actual(draft)

    monkeypatch.setattr(api, "audit_response", slow)
    monkeypatch.setattr(api, "AUDIT_SECONDS", 0.03)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app),
                                     base_url="http://127.0.0.1") as client:
            try:
                first = await client.post("/audit", json=draft())
                assert first.status_code == 504
                assert first.json()["error"]["code"] == "operation_timeout"
                worker = api.app.state.worker
                assert worker is not None and not worker.done()
                assert (await client.post("/audit", json=draft())).status_code == 429
            finally:
                release.set()
                if api.app.state.worker is not None:
                    await asyncio.shield(api.app.state.worker)

    asyncio.run(exercise())
