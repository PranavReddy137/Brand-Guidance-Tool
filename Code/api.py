"""Local HTTP interface for Brand Guidance Tool."""

import asyncio
from functools import partial
from html import escape
import json
import os
from typing import Annotated, Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

import local_engine
from LLMScript import MODEL, _local_client
from src.config import MAX_TEXT_LENGTH
from src.ngo_profile import NGO_PROFILE_ID, ngo_guidelines, ngo_profile

MAX_SENTENCES = 4
MAX_BODY_BYTES = 32 * 1024
AUDIT_SECONDS = 90
READINESS_SECONDS = 45
CheckStatus = Literal["passed", "failed", "unavailable"]
ProfileId = Literal["harbor-access-network", "cedar-tool-library"]
Availability = Literal["available", "unavailable", "unknown"]


class AuditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: Annotated[str, Field(min_length=1, max_length=MAX_TEXT_LENGTH)]
    profile: ProfileId

    @field_validator("text")
    @classmethod
    def require_text(cls, value):
        if not value.strip():
            raise ValueError("A draft is required.")
        return value


class ApiErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ApiErrorBody


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessChecks(BaseModel):
    segmentation: Availability = "unknown"
    rule: Availability = "unknown"
    context: Availability = "unknown"
    tone: Availability = "unknown"
    ollama: Availability = "unknown"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "unavailable", "busy"]
    checks: ReadinessChecks


class ProfileResponse(BaseModel):
    id: ProfileId
    name: str
    guidelines: str
    synthetic: Literal[True] = True


class TerminologyEdit(BaseModel):
    start: int
    end: int
    original: str
    replacement: str
    guideline: str
    automatic: bool


class CheckDetails(BaseModel):
    similarity: float | None = None
    threshold: float | None = None
    unconstructive_score: float | None = None
    voice_score: float | None = None
    direct_insult_rule: bool | None = None
    rule_count: int | None = None
    matched_phrases: list[str] | None = None
    terminology_edits: list[TerminologyEdit] | None = None
    changes: list[str] | None = None


class CheckResponse(BaseModel):
    filter_name: Literal["context", "tone", "rule", "claims"]
    status: CheckStatus
    reason: str
    details: CheckDetails
    seconds: float


class GenerationResponse(BaseModel):
    status: Literal["succeeded", "invalid", "declined", "failed", "timeout", "unavailable"]
    invoked: bool
    seconds: float
    failure_category: str | None = None
    method: Literal["terminology"] | None = None
    reason: str


class AttemptResponse(BaseModel):
    generation: GenerationResponse
    checks: list[CheckResponse]
    verification_status: CheckStatus | Literal["not_run"]


class SentenceResponse(BaseModel):
    index: int
    text: str
    initial_status: CheckStatus
    final_validation_status: CheckStatus
    violation_reasons: list[str]
    checks: list[CheckResponse]
    correction_status: Literal[
        "not_required", "blocked", "verified", "review", "declined", "exhausted",
        "invalid", "failed", "timeout", "unavailable", "unchanged",
    ]
    candidate_for_review: str | None = None
    suggestion: str | None = None
    educational_feedback: str | None = None
    final_candidate_checks: list[CheckResponse]
    attempts: list[AttemptResponse]


class LlmMetrics(BaseModel):
    attempted: int
    successful: int
    failed: int
    retries: int
    generation_seconds: float


class AuditMetrics(BaseModel):
    llm: LlmMetrics
    filter_setup_seconds: dict[str, float]
    filter_seconds: dict[str, float]
    elapsed_seconds: float


class AuditResponse(BaseModel):
    processing_status: Literal["completed", "unavailable"]
    validation_status: CheckStatus
    original_text: str
    profile: ProfileId
    total_sentences: int
    flagged_count: int
    sentences: list[SentenceResponse]
    metrics: AuditMetrics
    human_review_required: Literal[True] = True
    review_message: str = (
        "Review each result and validate factual claims and publishing requirements independently."
    )
    error: ApiErrorBody | None = None


class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        self.message = message


def error_response(status, code, message):
    payload = ErrorResponse(error=ApiErrorBody(code=code, message=message))
    return JSONResponse(status_code=status, content=payload.model_dump())


class AuditBodyLimit:
    """Bound the JSON request before FastAPI buffers and validates it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/audit" or scope["method"] != "POST":
            return await self.app(scope, receive, send)

        body = bytearray()
        try:
            async with asyncio.timeout(10):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > MAX_BODY_BYTES:
                        response = error_response(413, "body_too_large", "The audit request body is too large.")
                        return await response(scope, receive, send)
                    body.extend(chunk)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            response = error_response(408, "body_timeout", "The audit request body arrived too slowly.")
            return await response(scope, receive, send)

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            content = bytes(body)
            body = None
            return {"type": "http.request", "body": content, "more_body": False}

        return await self.app(scope, replay, send)


def observe_task(state, task):
    if state.worker is task:
        state.worker = None
    if not task.cancelled():
        task.exception()


async def run_exclusive(request: Request, work, seconds: float):
    """Keep the worker slot until the synchronous job really exits."""
    running = getattr(request.app.state, "worker", None)
    if running is not None and not running.done():
        raise ApiError(429, "worker_busy", "An audit or readiness check is already running.")
    worker = asyncio.create_task(asyncio.to_thread(work))
    request.app.state.worker = worker
    worker.add_done_callback(partial(observe_task, request.app.state))
    try:
        return await asyncio.wait_for(asyncio.shield(worker), timeout=seconds)
    except ApiError:
        raise
    except TimeoutError:
        raise ApiError(504, "operation_timeout", "The local processing deadline elapsed.") from None
    except Exception:
        raise ApiError(500, "processing_error", "The local operation could not complete.") from None


def inspect_readiness():
    checks = {}
    try:
        checks["segmentation"] = "available" if local_engine.segment_text("Local readiness check.") else "unavailable"
    except Exception:
        checks["segmentation"] = "unavailable"

    filters, _ = local_engine._load_filters(NGO_PROFILE_ID)
    checks.update({key: "available" if value is not None else "unavailable" for key, value in filters.items()})
    try:
        client = _local_client(os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"))
        model_ready = any(entry.model == MODEL for entry in client.list().models)
        checks["ollama"] = "available" if model_ready else "unavailable"
    except Exception:
        checks["ollama"] = "unavailable"
    return ReadinessChecks.model_validate(checks)


def audit_response(draft: AuditRequest):
    try:
        sentences = local_engine.segment_text(draft.text)
    except Exception:
        raise ApiError(503, "segmentation_unavailable", "Sentence segmentation is unavailable.") from None
    if not sentences or len(sentences) > MAX_SENTENCES:
        raise ApiError(422, "sentence_limit", f"Enter between 1 and {MAX_SENTENCES} auditable sentences.")

    result = local_engine.run_isolated_compliance_audit(draft.text, draft.profile)
    if result["status"] in {"invalid", "empty"}:
        raise ApiError(422, "invalid_draft", "The draft could not be audited.")

    rows = result["sentences_list"]
    unavailable = result["status"] == "unavailable" or any(
        row["correction_status"] == "unavailable" for row in rows
    )
    reports = []
    for row in rows:
        candidate = row["final_candidate"]
        verified = (
            candidate is not None and candidate == row["corrected_sentence"]
            and row["correction_status"] == "verified" and row["final_validation_status"] == "passed"
        )
        reports.append(SentenceResponse.model_validate({
            **row,
            "candidate_for_review": candidate,
            "suggestion": candidate if verified else None,
            "educational_feedback": row["educational_feedback"] if verified else None,
        }))
    return AuditResponse(
        profile=draft.profile, original_text=draft.text,
        processing_status="unavailable" if unavailable else "completed",
        validation_status=result["status"], total_sentences=result["total_sentences"],
        flagged_count=result["flagged_count"], sentences=reports, metrics=result["metrics"],
        error=ApiErrorBody(code="model_unavailable", message="A local model or required check is unavailable.")
        if unavailable else None,
    )


app = FastAPI(
    title="Brand Guidance Tool",
    description="Local writing checks for volunteer communications. Review suggestions before use.",
    docs_url=None, redoc_url=None,
)
app.add_middleware(AuditBodyLimit)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(ApiError)
async def handle_api_error(request: Request, error: ApiError):
    return error_response(error.status, error.code, error.message)


@app.exception_handler(RequestValidationError)
async def handle_invalid_request(request: Request, error: RequestValidationError):
    return error_response(422, "invalid_request",
                          f"Provide the synthetic profile ID and a draft of up to {MAX_TEXT_LENGTH} characters.")


@app.get("/health", response_model=HealthResponse)
async def health():
    """Check process liveness without loading models."""
    return HealthResponse()


@app.get("/ready", response_model=ReadinessResponse, responses={503: {"model": ReadinessResponse}})
async def ready(request: Request):
    """Check all required local components, including the cached Ollama model."""
    try:
        checks = await run_exclusive(request, inspect_readiness, READINESS_SECONDS)
    except ApiError as error:
        if error.status not in {429, 504}:
            raise
        checks = ReadinessChecks()
        payload = ReadinessResponse(status="busy" if error.status == 429 else "unavailable", checks=checks)
    else:
        payload = ReadinessResponse(
            status="ready" if all(status == "available" for status in checks.model_dump().values())
            else "unavailable", checks=checks,
        )
    return payload if payload.status == "ready" else JSONResponse(status_code=503, content=payload.model_dump())


@app.get("/profiles", response_model=list[ProfileResponse])
async def profiles():
    """List the fictional profile available through the local API."""
    return [ProfileResponse(id=NGO_PROFILE_ID, name=ngo_profile()["name"] + " (fictional NGO)",
                            guidelines=ngo_guidelines())]


@app.post("/audit", response_model=AuditResponse, responses={
    408: {"model": ErrorResponse}, 413: {"model": ErrorResponse}, 422: {"model": ErrorResponse},
    429: {"model": ErrorResponse}, 500: {"model": ErrorResponse},
    503: {"model": AuditResponse | ErrorResponse}, 504: {"model": ErrorResponse},
})
async def audit(draft: AuditRequest, request: Request):
    """Run the current checks and return any suggestion separately from the original draft."""
    result = await run_exclusive(request, partial(audit_response, draft), AUDIT_SECONDS)
    if result.processing_status == "unavailable":
        return JSONResponse(status_code=503, content=result.model_dump(mode="json"))
    return result


@app.get("/docs", include_in_schema=False, response_class=HTMLResponse)
async def docs():
    """Render the generated contract without loading resources from a CDN."""
    specification = app.openapi()
    operations = []
    for path, methods in specification["paths"].items():
        for method, operation in methods.items():
            operations.append(
                f"<li><strong>{escape(method.upper())} {escape(path)}</strong> "
                f"{escape(operation.get('description', ''))}</li>"
            )
    schemas = escape(json.dumps(specification["components"]["schemas"], indent=2))
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Brand Guidance Tool API</title><main>'
        '<h1>Brand Guidance Tool API</h1><p><a href="/openapi.json">OpenAPI JSON</a></p>'
        f'<ul>{"".join(operations)}</ul><details><summary>Request and response schemas</summary>'
        f'<pre>{schemas}</pre></details></main></html>'
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000, workers=1, access_log=False)
