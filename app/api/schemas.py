from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EXAMPLE_TEXT = (
    "Python — это высокоуровневый язык программирования. Он делает упор на читаемость кода. "
    "Он поддерживает несколько парадигм программирования. У него большая стандартная библиотека."
)


# Модель запроса также задаёт ограничения и примеры для OpenAPI.
class SummarizeRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        title="Запрос суммаризации",
        json_schema_extra={
            "examples": [{"text": _EXAMPLE_TEXT, "max_sentences": 2, "language": "auto"}]
        },
    )

    text: str = Field(
        ...,
        title="Текст",
        description="Исходный текст для суммаризации (длина ограничена настройками сервиса).",
    )
    max_sentences: int = Field(
        3,
        ge=1,
        le=10,
        title="Максимум предложений",
        description="Максимальное число предложений в результате (от 1 до 10).",
    )
    language: Literal["auto", "ru", "en"] = Field(
        "auto",
        title="Язык результата",
        description="`auto` — язык исходного текста, `ru` — русский, `en` — английский.",
    )

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        # Убираем внешние пробелы до бизнес-валидации и обработки текста.
        return v.strip()


# Схемы ответа фиксируют публичный формат результата и ошибок.
class SummarizeResponse(BaseModel):
    model_config = ConfigDict(title="Ответ суммаризации")

    summary: str = Field(..., title="Пересказ", description="Краткое изложение исходного текста.")
    source: Literal["llm", "cache", "fallback"] = Field(
        ...,
        title="Источник ответа",
        description=(
            "`llm` — сгенерирован моделью, `cache` — взят из кеша, "
            "`fallback` — резервный пересказ без LLM (первые предложения текста)."
        ),
    )
    cached: bool = Field(..., title="Из кеша", description="`true`, если ответ взят из кеша.")
    degraded: bool = Field(
        ...,
        title="Деградированный режим",
        description="`true`, если LLM была недоступна и использован резервный пересказ.",
    )
    model: str | None = Field(
        ...,
        title="Модель",
        description="Модель, сгенерировавшая ответ. `null` для резервного пересказа.",
    )
    latency_ms: int = Field(
        ..., title="Время обработки", description="Время обработки запроса, мс."
    )
    request_id: str = Field(
        ...,
        title="Идентификатор запроса",
        description="Совпадает с заголовком `X-Request-ID` и полем `request_id` в логах.",
    )
    warning: str | None = Field(
        None,
        title="Предупреждение",
        description="Пояснение при деградированном режиме. `null` при штатной работе.",
    )


class HealthResponse(BaseModel):
    model_config = ConfigDict(title="Состояние сервиса")

    status: str = Field(..., title="Статус", description="`ok`, если сервис работает.")
    env: Literal["dev", "prod"] = Field(
        ..., title="Окружение", description="Активный профиль конфигурации."
    )
    llm_configured: bool = Field(
        ...,
        title="LLM настроена",
        description="`true`, если задан `LLM_API_KEY`. Ключ при этом не раскрывается.",
    )


class ErrorDetail(BaseModel):
    model_config = ConfigDict(title="Деталь ошибки")

    field: str = Field(..., title="Поле", description="Имя поля запроса, в котором найдена ошибка.")
    message: str = Field(..., title="Сообщение", description="Что именно не так с полем.")


class ErrorBody(BaseModel):
    model_config = ConfigDict(title="Тело ошибки")

    code: str = Field(
        ...,
        title="Код ошибки",
        description=(
            "Машинный код: `validation_error`, `llm_unavailable`, `llm_invalid_output`, "
            "`internal_error`, `http_error`."
        ),
    )
    message: str = Field(..., title="Сообщение", description="Описание ошибки на русском языке.")
    details: list[ErrorDetail] | None = Field(
        None, title="Детали", description="Список проблем по полям (если применимо)."
    )
    request_id: str = Field(
        ..., title="Идентификатор запроса", description="Для поиска запроса в логах."
    )


class ErrorResponse(BaseModel):
    model_config = ConfigDict(title="Ответ с ошибкой")

    error: ErrorBody = Field(..., title="Ошибка")
