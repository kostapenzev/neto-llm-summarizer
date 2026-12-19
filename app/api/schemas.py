from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SummarizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., description="Исходный текст для суммаризации")
    max_sentences: int = Field(3, ge=1, le=10, description="Максимум предложений в результате")
    language: Literal["auto", "ru", "en"] = Field("auto", description="Язык результата")

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class SummarizeResponse(BaseModel):
    summary: str
    source: Literal["llm", "cache", "fallback"]
    cached: bool
    degraded: bool
    model: str | None
    latency_ms: int
    request_id: str
    warning: str | None = None


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorBody
