"""Бизнес-логика: пайплайн cache -> prompt -> LLM -> post-process -> cache | fallback."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Literal, Protocol

from app.config.settings import Settings
from app.errors import UpstreamError
from app.llm.client import LLMResult
from app.llm.prompts import PROMPT_VERSION, build_messages
from app.postprocess.cleaner import clean_summary, fallback_summary
from app.postprocess.text import normalize_whitespace
from app.services.cache import TTLCache, make_cache_key

logger = logging.getLogger(__name__)

Source = Literal["llm", "cache", "fallback"]


class LLMProtocol(Protocol):
    async def complete(self, messages: list[dict[str, str]]) -> LLMResult: ...


@dataclass(frozen=True)
class SummaryResult:
    summary: str
    source: Source
    model: str | None
    degraded: bool
    latency_ms: int
    warning: str | None = None


class SummarizerService:
    def __init__(self, settings: Settings, llm: LLMProtocol, cache: TTLCache | None) -> None:
        self._s = settings
        self._llm = llm
        self._cache = cache if settings.cache_enabled else None

    async def summarize(self, text: str, max_sentences: int, language: str) -> SummaryResult:
        started = time.perf_counter()

        def elapsed() -> int:
            return round((time.perf_counter() - started) * 1000)

        # Нормализация обеспечивает единый кеш-ключ для текста с разными пробелами.
        normalized = normalize_whitespace(text)
        key = make_cache_key(
            v=PROMPT_VERSION,
            model=self._s.llm_model,
            text=normalized,
            max_sentences=max_sentences,
            language=language,
        )

        if self._cache is not None:
            hit = self._cache.get(key)
            if hit is not None:
                # Кешированный результат не требует формирования промпта или вызова LLM.
                logger.info("cache_hit", extra={"cache_key": key[:12]})
                return SummaryResult(hit["summary"], "cache", hit["model"], False, elapsed())
            logger.info("cache_miss", extra={"cache_key": key[:12]})

        messages = build_messages(normalized, max_sentences, language)
        # Текст пользователя и промпт НЕ логируются ни на одном уровне: только метаданные.
        logger.info(
            "prompt_built",
            extra={
                "prompt_version": PROMPT_VERSION,
                "input_chars": len(normalized),
                "prompt_chars": sum(len(m["content"]) for m in messages),
            },
        )

        try:
            llm_result = await self._llm.complete(messages)
            summary = clean_summary(
                llm_result.text,
                max_sentences=max_sentences,
                max_chars=self._s.output_max_chars,
                min_chars=self._s.output_min_chars,
            )
        except UpstreamError as exc:
            logger.error(
                "llm_pipeline_failed",
                extra={"error_type": type(exc).__name__, "error": str(exc)},
            )
            if not self._s.fallback_enabled:
                raise
            # При включённом fallback возвращаем первые предложения и не кешируем их.
            fb = fallback_summary(
                normalized, max_sentences=max_sentences, max_chars=self._s.output_max_chars
            )
            logger.warning("fallback_used", extra={"summary_chars": len(fb)})
            return SummaryResult(
                fb,
                "fallback",
                None,
                True,
                elapsed(),
                warning="LLM недоступна: возвращён экстрактивный пересказ (первые предложения).",
            )

        if self._cache is not None:
            # В кеш попадают только очищенные ответы, успешно полученные от модели.
            self._cache.set(key, {"summary": summary, "model": llm_result.model})
        logger.info("summary_ready", extra={"summary_chars": len(summary), "source": "llm"})
        return SummaryResult(summary, "llm", llm_result.model, False, elapsed())
