"""Точка входа: сборка приложения, middleware, обработчики ошибок."""

from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import TAG_SUMMARIZE, TAG_SYSTEM, router
from app.config.settings import Settings, get_settings
from app.errors import InputValidationError, UpstreamError
from app.llm.client import LLMClient
from app.logging_config import configure_logging, request_id_ctx
from app.services.cache import TTLCache
from app.services.summarizer import LLMProtocol, SummarizerService

logger = logging.getLogger(__name__)
_RID_OK = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_HTTP_MESSAGES = {404: "Ресурс не найден", 405: "Метод не поддерживается"}
_VALIDATION_MESSAGES = {
    "missing": "Обязательное поле отсутствует",
    "extra_forbidden": "Лишнее поле не допускается",
    "string_type": "Значение должно быть строкой",
    "int_type": "Значение должно быть целым числом",
    "int_parsing": "Значение должно быть целым числом",
    "json_invalid": "Некорректный JSON в теле запроса",
    "model_attributes_type": "Тело запроса должно быть JSON-объектом",
    "dict_type": "Тело запроса должно быть JSON-объектом",
}


def _translate_validation_error(err: dict) -> str:
    """Переводит стандартные сообщения Pydantic на русский."""
    kind, ctx = err["type"], err.get("ctx") or {}
    if kind == "less_than_equal":
        return f"Значение должно быть не больше {ctx.get('le')}"
    if kind == "greater_than_equal":
        return f"Значение должно быть не меньше {ctx.get('ge')}"
    if kind == "literal_error":
        expected = str(ctx.get("expected", "")).replace(" or ", " или ")
        return f"Недопустимое значение. Допустимо: {expected}"
    return _VALIDATION_MESSAGES.get(kind, err["msg"])


def _error(request: Request, status: int, code: str, message: str, details=None) -> JSONResponse:
    # Все обработчики ошибок используют единый конверт с идентификатором запроса.
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": getattr(request.state, "request_id", "-"),
        }
    }
    return JSONResponse(status_code=status, content=body)


def create_app(
    settings: Settings | None = None,
    llm_client: LLMProtocol | None = None,
    cache: TTLCache | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="LLM-суммаризатор",
        version="1.0.0",
        description=(
            "Сервис суммаризации текста на базе LLM. При недоступности модели возвращает "
            "резервный ответ (fallback) вместо ошибки.\n\n"
            "Все ошибки имеют единый формат "
            '`{"error": {code, message, details, request_id}}`.'
        ),
        openapi_tags=[
            {"name": TAG_SUMMARIZE, "description": "Обработка текста с помощью LLM."},
            {"name": TAG_SYSTEM, "description": "Служебные эндпоинты."},
        ],
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    # Зависимости приложения хранятся в state, чтобы их можно было заменить в тестах.
    app.state.service = SummarizerService(
        settings,
        llm_client or LLMClient(settings),
        cache or TTLCache(settings.cache_ttl_seconds, settings.cache_max_entries),
    )
    app.include_router(router)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        # Принимаем только безопасный формат ID; иначе генерируем новый.
        incoming = request.headers.get("X-Request-ID", "")
        rid = incoming if _RID_OK.match(incoming) else uuid.uuid4().hex[:16]
        request.state.request_id = rid
        token = request_id_ctx.set(rid)
        started = time.perf_counter()
        logger.info(
            "request_received", extra={"http_method": request.method, "path": request.url.path}
        )
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled_error")
            response = _error(request, 500, "internal_error", "Внутренняя ошибка сервера")
        response.headers["X-Request-ID"] = rid
        logger.info(
            "request_completed",
            extra={
                "status": response.status_code,
                "latency_ms": round((time.perf_counter() - started) * 1000),
            },
        )
        request_id_ctx.reset(token)
        return response

    @app.exception_handler(RequestValidationError)
    async def on_schema_error(request: Request, exc: RequestValidationError):
        # Ошибки схемы преобразуются в локализованные детали единого формата.
        details = [
            {
                "field": "body"
                if e["type"] == "json_invalid"
                else ".".join(str(p) for p in e["loc"][1:]) or "body",
                "message": _translate_validation_error(e),
            }
            for e in exc.errors()
        ]
        logger.warning("validation_failed", extra={"errors": len(details)})
        return _error(request, 422, "validation_error", "Некорректный запрос", details)

    @app.exception_handler(InputValidationError)
    async def on_input_error(request: Request, exc: InputValidationError):
        logger.warning("validation_failed", extra={"field": exc.field, "error": exc.message})
        details = [{"field": exc.field or "body", "message": exc.message}]
        return _error(request, 422, "validation_error", exc.message, details)

    @app.exception_handler(UpstreamError)
    async def on_upstream_error(request: Request, exc: UpstreamError):
        return _error(request, exc.status_code, exc.code, "Сервис LLM недоступен")

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(request: Request, exc: StarletteHTTPException):
        message = _HTTP_MESSAGES.get(exc.status_code, str(exc.detail))
        return _error(request, exc.status_code, "http_error", message)

    return app


app = create_app()
