from __future__ import annotations

import logging

from fastapi import APIRouter, Request

from app.api.schemas import ErrorResponse, HealthResponse, SummarizeRequest, SummarizeResponse
from app.errors import InputValidationError

logger = logging.getLogger(__name__)
router = APIRouter()

TAG_SUMMARIZE = "Суммаризация"
TAG_SYSTEM = "Служебные"

SUMMARIZE_RESPONSES = {
    422: {
        "model": ErrorResponse,
        "description": (
            "Ошибка валидации входных данных: нет обязательного поля, текст слишком короткий "
            "или длинный, значение вне допустимого диапазона, лишнее поле, некорректный JSON."
        ),
    },
    500: {
        "model": ErrorResponse,
        "description": "Непредвиденная внутренняя ошибка сервера (подробности только в логах).",
    },
    502: {
        "model": ErrorResponse,
        "description": (
            "Модель вернула непригодный ответ. Возвращается только при `FALLBACK_ENABLED=false`."
        ),
    },
    503: {
        "model": ErrorResponse,
        "description": "LLM недоступна. Возвращается только при `FALLBACK_ENABLED=false`.",
    },
}


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Проверка работоспособности",
    description="Возвращает состояние сервиса. Не обращается к внешней LLM.",
    response_description="Сервис работает.",
    tags=[TAG_SYSTEM],
)
async def health(request: Request) -> HealthResponse:
    # Проверка сообщает состояние конфигурации, не выполняя запрос к LLM.
    s = request.app.state.settings
    return HealthResponse(status="ok", env=s.app_env, llm_configured=s.has_api_key)


@router.post(
    "/summarize",
    response_model=SummarizeResponse,
    summary="Суммаризация текста",
    description=(
        "Возвращает краткое изложение переданного текста.\n\n"
        "Порядок обработки: валидация → поиск в кеше → формирование промпта → вызов LLM "
        "(с таймаутом и повторами) → очистка ответа.\n\n"
        "Если LLM недоступна, сервис не падает, а возвращает **резервный пересказ** "
        "(первые предложения текста): `source = fallback`, `degraded = true`. "
        "Такой ответ не кешируется."
    ),
    response_description=(
        "Успешный ответ. Поле `source` показывает, откуда взят пересказ: "
        "`llm`, `cache` или `fallback`."
    ),
    responses=SUMMARIZE_RESPONSES,
    tags=[TAG_SUMMARIZE],
)
async def summarize(payload: SummarizeRequest, request: Request) -> SummarizeResponse:
    s = request.app.state.settings
    n = len(payload.text)
    # Бизнес-ограничения длины берутся из настроек, а не задаются в схеме API.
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
    # Источник ответа определяет, был ли использован кеш; fallback отмечается отдельно.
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
