"""HTTP API, called only by aggregate-service (internal secret).

POST queues a review and hands it to the worker over Kafka, so it runs in
the background: the reviewer can leave the page and come back to the result.
"""

import hmac
import logging
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.db import AiReview, Session, create_tables
from app.kafka import AI_REVIEW_REQUESTED, producer

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-service")

RequestType = Literal["ADMIN_ACCESS", "CREATE_ORG", "JOIN_ORG"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_tables()
    app.state.producer = producer()
    await app.state.producer.start()
    yield
    await app.state.producer.stop()


app = FastAPI(title="nexora ai-service", lifespan=lifespan, docs_url=None, redoc_url=None)


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status, self.code, self.message = status, code, message


def reply(status: int, code: str, message: str, data: Any = None) -> JSONResponse:
    """The envelope every Nexora service returns."""
    body = {"success": status < 400, "code": code, "message": message}
    if data is not None:
        body["data"] = data
    return JSONResponse(status_code=status, content=body)


@app.exception_handler(ServiceError)
async def _service_error(_: Request, error: ServiceError):
    return reply(error.status, error.code, error.message)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, error: RequestValidationError):
    return reply(400, "VALIDATION_ERROR", str(error.errors()[:3]))


def internal_only(x_internal_secret: str = Header(default="")) -> None:
    if not hmac.compare_digest(x_internal_secret.encode(), settings().internal_service_secret.encode()):
        raise ServiceError(401, "UNAUTHORIZED_SERVICE", "Unauthorized")


def serialize(review: AiReview) -> dict[str, Any]:
    """AiReview in @nexora/shared/types/ai-review."""
    result = review.result or {}
    findings = result.get("findings") or {}
    checks = result.get("checks") or []
    counted = [c for c in checks if c["status"] != "NOT_APPLICABLE"]
    return {
        "review": {
            "status": review.status,
            "score": review.score,
            "recommendation": review.recommendation,
            "counts": {s.lower(): sum(c["status"] == s for c in counted) for s in ("PASS", "WARN", "FAIL")},
            "overallSummary": findings.get("overallSummary"),
            "strengths": findings.get("strengths", []),
            "concerns": findings.get("concerns", []),
            "questionsForApplicant": findings.get("questionsForApplicant", []),
            "address": findings.get("address"),
            "documents": findings.get("documents", []),
            "otherChecks": findings.get("otherChecks", []),
            "requestedByUserId": review.requested_by_user_id,
            "modelId": review.model_id,
            "createdAt": review.created_at.isoformat(),
            "completedAt": review.completed_at.isoformat() if review.completed_at else None,
        }
    }


class StartReviewBody(BaseModel):
    requestedByUserId: str = Field(min_length=1, max_length=64)
    language: str = Field(pattern=r"^[a-z]{2}$")
    # aggregate-service's snapshot of the request page: requestType,
    # requestId, userId, countryCodes, request (with proposedDocuments),
    # applicant, profile, organization.
    input: dict[str, Any]


async def _publish(review: AiReview) -> None:
    try:
        await app.state.producer.send_and_wait(AI_REVIEW_REQUESTED, {"reviewId": review.id}, key=review.request_id)
    except Exception as error:
        log.exception("Couldn't queue AI review %s", review.id)
        raise ServiceError(503, "AI_REVIEW_UNAVAILABLE", "AI review can't be started right now") from error


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ai-service"}


@app.post("/internal/v1/reviews", dependencies=[Depends(internal_only)])
async def start_review(body: StartReviewBody):
    """One review per request. A second call gets AI_REVIEW_EXISTS, except
    after a FAILED review, which may be started once more."""
    request_type, request_id = body.input.get("requestType"), body.input.get("requestId")
    if request_type not in ("ADMIN_ACCESS", "CREATE_ORG", "JOIN_ORG") or not request_id:
        raise ServiceError(400, "VALIDATION_ERROR", "input.requestType and input.requestId are required")

    async with Session() as session:
        review = AiReview(
            request_type=request_type,
            request_id=request_id,
            requested_by_user_id=body.requestedByUserId,
            language=body.language,
            input=body.input,
        )
        session.add(review)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            review = await session.scalar(
                select(AiReview).where(AiReview.request_type == request_type, AiReview.request_id == request_id)
            )
            if review is None or review.status != "FAILED":
                raise ServiceError(409, "AI_REVIEW_EXISTS", "This request already has an AI review") from None
            # Nothing came of the failed one: run it again, with today's snapshot.
            review.status, review.error, review.input, review.language = "QUEUED", None, body.input, body.language
            review.requested_by_user_id = body.requestedByUserId
            await session.commit()

        try:
            await _publish(review)
        except ServiceError:
            # Not queued: don't leave a review that would never run.
            review.status, review.error = "FAILED", "Could not be queued"
            await session.commit()
            raise

    return reply(202, "AI_REVIEW.QUEUED", "AI review started", serialize(review))


@app.get("/internal/v1/reviews/{request_type}/{request_id}", dependencies=[Depends(internal_only)])
async def get_review(request_type: RequestType, request_id: str):
    async with Session() as session:
        review = await session.scalar(
            select(AiReview).where(AiReview.request_type == request_type, AiReview.request_id == request_id)
        )
    if review is None:
        raise ServiceError(404, "AI_REVIEW_NOT_FOUND", "No AI review for this request yet")
    return reply(200, "AI_REVIEW.FOUND", "AI review", serialize(review))
