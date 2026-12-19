from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from app.api.schemas import ErrorResponse, SummarizeRequest, SummarizeResponse
from app.errors import InputValidationError

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", tags=["system"])
async def health(request: Request) -> dict:
    s = request.app.state.settings
    return {"status": "ok", "env": s.app_env, "llm_configured": s.has_api_key}


@router.post(
    "/summarize",
    response_model=SummarizeResponse,
    responses={
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    tags=["summarize"],
)
async def summarize(payload: SummarizeRequest, request: Request) -> SummarizeResponse:
    s = request.app.state.settings
    n = len(payload.text)
    if n < s.input_min_chars:
        raise InputValidationError(
            f"Текст должен содержать не менее {s.input_min_chars} символов", "text"
        )
    if n > s.input_max_chars:
        raise InputValidationError(
            f"Текст должен содержать не более {s.input_max_chars} символов", "text"
        )

    logger.info(
        "summarize_request",
        extra={"chars": n, "max_sentences": payload.max_sentences, "language": payload.language},
    )
    result = await request.app.state.service.summarize(
        payload.text, payload.max_sentences, payload.language
    )
    return SummarizeResponse(
        summary=result.summary,
        source=result.source,
        cached=result.source == "cache",
        degraded=result.degraded,
        model=result.model,
        latency_ms=result.latency_ms,
        request_id=request.state.request_id,
        warning=result.warning,
    )
