"""One review: documents → Claude → strict score → saved."""

import asyncio
import base64
import json
import logging
from functools import lru_cache
from types import SimpleNamespace
from typing import Any

import boto3
import httpx
from botocore.config import Config as BotoConfig
from anthropic import AsyncAnthropicBedrockMantle

from app.config import settings
from app.db import AiReview, Session, now
from app.prompt import PROMPT_VERSION, SYSTEM, Findings, output_schema

log = logging.getLogger("ai-service")

# --- Strict scoring --------------------------------------------------------

WEIGHT = {"BLOCKER": 10, "MAJOR": 5, "MINOR": 2}
POINTS = {"PASS": 1.0, "WARN": 0.5, "FAIL": 0.0}

# Severity of each fixed check is ours, not the model's.
ADDRESS_CHECKS = {
    "postalCodeExists": "MAJOR",
    "postalCodeMatchesCity": "MAJOR",
    "postalCodeMatchesState": "MAJOR",
    "cityStateCountryConsistent": "MAJOR",
    "streetAddressComplete": "MINOR",
    "matchesAddressProof": "MAJOR",
}
# Answered for every address; "not applicable" counts as unverified.
CORE_ADDRESS_CHECKS = {"postalCodeExists", "postalCodeMatchesCity", "postalCodeMatchesState", "cityStateCountryConsistent"}
DOCUMENT_CHECKS = {
    "rightDocumentType": "BLOCKER",
    "legible": "MAJOR",
    "notExpired": "BLOCKER",
    "noSignsOfTampering": "BLOCKER",
    "detailsMatchApplication": "MAJOR",
}
APPROVE_FROM = 90
REJECT_BELOW = 60
BLOCKER_CAP = 39


def flatten(findings: Findings, uploaded: list[str]) -> list[dict[str, Any]]:
    """Every verdict as one scored check: {area, key, document, status, severity, detail}."""
    data = findings.model_dump(by_alias=True)
    checks: list[dict[str, Any]] = []

    for key, severity in ADDRESS_CHECKS.items():
        verdict = data["address"][key]
        status = verdict["status"]
        if status == "NOT_APPLICABLE" and key in CORE_ADDRESS_CHECKS:
            status = "WARN"  # strict: an address check that wasn't done isn't a pass
        checks.append({"area": "ADDRESS", "key": key, "document": None, "status": status,
                       "severity": severity, "detail": verdict["detail"]})

    reviewed = set()
    for document in data["documents"]:
        reviewed.add(document["fileName"])
        for key, severity in DOCUMENT_CHECKS.items():
            verdict = document[key]
            checks.append({"area": "DOCUMENTS", "key": key, "document": document["fileName"],
                           "status": verdict["status"], "severity": severity, "detail": verdict["detail"]})

    # Strict: every uploaded file must have been reviewed.
    for name in uploaded:
        if name not in reviewed:
            checks.append({"area": "DOCUMENTS", "key": "reviewed", "document": name, "status": "FAIL",
                           "severity": "MAJOR", "detail": "This document was not reviewed."})

    for check in data["otherChecks"]:
        checks.append({"area": check["category"], "key": None, "document": None, "title": check["title"],
                       "status": check["status"], "severity": check["severity"], "detail": check["detail"]})
    return checks


def score(checks: list[dict[str, Any]]) -> tuple[int, str]:
    """Strict: APPROVE only with a high score, nothing failed and no doubt
    about the address or the documents."""
    scored = [c for c in checks if c["status"] != "NOT_APPLICABLE"]
    total = sum(WEIGHT[c["severity"]] for c in scored) or 1
    value = round(100 * sum(WEIGHT[c["severity"]] * POINTS[c["status"]] for c in scored) / total)

    failed = [c for c in scored if c["status"] == "FAIL"]
    doubtful = [c for c in scored if c["status"] == "WARN" and c["area"] in ("ADDRESS", "DOCUMENTS")]

    if any(c["severity"] == "BLOCKER" for c in failed):
        return min(value, BLOCKER_CAP), "REJECT"
    if value < REJECT_BELOW:
        return value, "REJECT"
    if value >= APPROVE_FROM and not failed and not doubtful:
        return value, "APPROVE"
    return value, "MANUAL_REVIEW"


# --- Input -----------------------------------------------------------------

# Internal ids, keys and bookkeeping: noise for the model.
_DROP = {
    "id", "onboardingId", "userId", "requestId", "objectKey", "checksumSha256", "profileImageKey",
    "proposedLogoObjectKey", "reviewedByUserId", "reviewedAt", "reviewComment", "applicationRevision",
    "createdAt", "updatedAt", "status", "profileStatus",
}


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if k not in _DROP and v not in (None, "", [])}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}


async def _document_blocks(documents: list[dict[str, Any]], acting_user_id: str) -> list[dict[str, Any]]:
    """Each uploaded document, labelled with its slot, as a PDF or image block."""
    if not documents:
        return []
    s = settings()
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        signed = await client.post(
            f"{s.media_service_url}/internal/v1/files/urls",
            headers={"x-internal-secret": s.internal_service_secret, "x-user-id": acting_user_id},
            json={"keys": [d["objectKey"] for d in documents]},
        )
        signed.raise_for_status()
        urls = signed.json()["data"]["urls"]

        blocks: list[dict[str, Any]] = []
        for i, d in enumerate(documents, start=1):
            label = f'Document {i}: "{d["originalFileName"]}", uploaded as {d["documentType"]}.'
            kind = d["contentType"]
            url = urls.get(d["objectKey"], {}).get("url")
            response = await client.get(url) if url else None
            if response is None or response.status_code != 200 or len(response.content) > s.max_file_bytes:
                blocks.append({"type": "text", "text": f"{label} It could not be downloaded; treat it as unverified."})
            elif kind == "application/pdf" or kind in IMAGE_TYPES:
                source = {"type": "base64", "media_type": kind,
                          "data": base64.standard_b64encode(response.content).decode()}
                blocks.append({"type": "text", "text": label})
                blocks.append({"type": "document" if kind == "application/pdf" else "image", "source": source})
            else:
                blocks.append({"type": "text", "text": f"{label} It is a {kind} file that can't be shown, so its "
                               "contents can't be verified; review it as unreadable."})
    return blocks


# --- Claude ----------------------------------------------------------------


@lru_cache
def _claude() -> AsyncAnthropicBedrockMantle:
    s = settings()
    return AsyncAnthropicBedrockMantle(aws_region=s.bedrock_region, aws_profile=s.aws_profile)


async def _ask(content: list[dict[str, Any]]):
    s = settings()
    async with _claude().messages.stream(
        model=s.bedrock_model_id,
        max_tokens=32000,
        system=SYSTEM,
        messages=[{"role": "user", "content": content}],
        output_config={"format": {"type": "json_schema", "schema": output_schema()}, "effort": s.ai_effort},
    ) as stream:
        message = await stream.get_final_message()
    if message.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"Claude stopped early: {message.stop_reason}")
    text = next(block.text for block in message.content if block.type == "text")
    return Findings.model_validate_json(text), message.usage


# --- Other Bedrock models (Converse API, e.g. Amazon Nova) ------------------

_TOOL = "submit_review"


@lru_cache
def _bedrock():
    s = settings()
    # AWS_BEARER_TOKEN_BEDROCK (a Bedrock API key), when set, is used instead of the profile's keys.
    session = boto3.Session(profile_name=s.aws_profile, region_name=s.bedrock_region)
    return session.client("bedrock-runtime", config=BotoConfig(read_timeout=600, retries={"max_attempts": 3}))


def _inline_refs(schema: dict) -> dict:
    """Tool schemas on Converse don't follow $ref; inline Pydantic's $defs."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].rsplit("/", 1)[-1]])
            return {k: walk(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


def _converse_blocks(content: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Messages-API blocks → Converse blocks."""
    blocks: list[dict[str, Any]] = []
    for i, block in enumerate(content, start=1):
        if block["type"] == "text":
            blocks.append({"text": block["text"]})
            continue
        raw = base64.standard_b64decode(block["source"]["data"])
        if block["type"] == "document":
            blocks.append({"document": {"format": "pdf", "name": f"Document {i}", "source": {"bytes": raw}}})
        else:
            fmt = block["source"]["media_type"].split("/", 1)[1]
            blocks.append({"image": {"format": fmt, "source": {"bytes": raw}}})
    return blocks


async def _ask_converse(content: list[dict[str, Any]]):
    s = settings()
    response = await asyncio.to_thread(
        _bedrock().converse,
        modelId=s.bedrock_model_id,
        system=[{"text": SYSTEM}],
        messages=[{"role": "user", "content": _converse_blocks(content)}],
        toolConfig={
            "tools": [{"toolSpec": {"name": _TOOL, "description": "Submit the review findings.",
                                    "inputSchema": {"json": _inline_refs(output_schema())}}}],
            "toolChoice": {"tool": {"name": _TOOL}},
        },
        inferenceConfig={"maxTokens": 16000, "temperature": 0},
    )
    if response["stopReason"] != "tool_use":
        raise RuntimeError(f"Model stopped early: {response['stopReason']}")
    tool_input = next(b["toolUse"]["input"] for b in response["output"]["message"]["content"] if "toolUse" in b)
    usage = SimpleNamespace(input_tokens=response["usage"]["inputTokens"],
                            output_tokens=response["usage"]["outputTokens"])
    return Findings.model_validate(tool_input), usage


async def _review(content: list[dict[str, Any]]):
    if settings().bedrock_model_id.startswith("anthropic."):
        return await _ask(content)
    return await _ask_converse(content)


# --- Run -------------------------------------------------------------------


async def run_review(review_id: str) -> None:
    """Called by the worker for each ai.review.requested message."""
    async with Session() as session:
        review = await session.get(AiReview, review_id)
        if review is None or review.status == "COMPLETED":
            return  # gone, or a redelivered message for a finished review
        review.status, review.started_at, review.error = "RUNNING", now(), None
        await session.commit()

        try:
            snapshot = review.input
            documents = snapshot["request"].get("proposedDocuments") or []
            content = await _document_blocks(documents, review.requested_by_user_id)
            application = _clean({k: v for k, v in snapshot.items() if k != "requestId"})
            content.append({
                "type": "text",
                "text": f"Write in this language: {review.language}\n\n<application>\n"
                + json.dumps(application, ensure_ascii=False, indent=1)
                + "\n</application>",
            })

            findings, usage = await _review(content)
            checks = flatten(findings, [d["originalFileName"] for d in documents])
            review.score, review.recommendation = score(checks)
            review.result = {"findings": findings.model_dump(by_alias=True), "checks": checks,
                             "promptVersion": PROMPT_VERSION}
            review.model_id = settings().bedrock_model_id
            review.input_tokens, review.output_tokens = usage.input_tokens, usage.output_tokens
            review.status = "COMPLETED"
        except Exception as error:  # noqa: BLE001 - shown as FAILED; details stay in the log
            log.exception("AI review %s failed", review_id)
            review.status, review.error = "FAILED", f"{type(error).__name__}: {error}"[:2000]

        review.completed_at = now()
        await session.commit()
