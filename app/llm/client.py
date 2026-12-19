"""Клиент OpenAI-совместимого chat/completions API: таймауты, ретраи, типизированные ошибки."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from app.config.settings import Settings
from app.llm.errors import (
    LLMAuthError,
    LLMBadResponseError,
    LLMError,
    LLMNetworkError,
    LLMNotConfiguredError,
    LLMRequestError,
    LLMServerError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._s = settings
        self._transport = transport  # для тестов (httpx.MockTransport)
        self._sleep = sleep

    async def complete(self, messages: list[dict[str, str]]) -> LLMResult:
        if not self._s.has_api_key:
            raise LLMNotConfiguredError("Не задан LLM_API_KEY")

        # Число попыток включает первоначальный вызов; задержка растёт экспоненциально.
        attempts = self._s.llm_max_retries + 1
        last: LLMError | None = None
        for attempt in range(1, attempts + 1):
            started = time.perf_counter()
            try:
                result = await self._call_once(messages)
            except LLMError as exc:
                last = exc
                logger.warning(
                    "llm_call_failed",
                    extra={
                        "attempt": attempt,
                        "max_attempts": attempts,
                        "error_type": type(exc).__name__,
                        "retryable": exc.retryable,
                        "latency_ms": round((time.perf_counter() - started) * 1000),
                    },
                )
                if not exc.retryable or attempt == attempts:
                    break
                await self._sleep(self._s.llm_retry_backoff_seconds * 2 ** (attempt - 1))
            else:
                logger.info(
                    "llm_response_received",
                    extra={
                        "attempt": attempt,
                        "model": result.model,
                        "chars": len(result.text),
                        "prompt_tokens": result.prompt_tokens,
                        "completion_tokens": result.completion_tokens,
                        "latency_ms": round((time.perf_counter() - started) * 1000),
                    },
                )
                return result
        assert last is not None
        raise last

    async def _call_once(self, messages: list[dict[str, str]]) -> LLMResult:
        # Используется совместимый с OpenAI маршрут и минимальный набор параметров запроса.
        url = self._s.llm_base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self._s.llm_api_key.get_secret_value()}"}  # type: ignore[union-attr]
        payload = {
            "model": self._s.llm_model,
            "messages": messages,
            "temperature": self._s.llm_temperature,
            "max_tokens": self._s.llm_max_output_tokens,
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self._s.llm_timeout_seconds), transport=self._transport
            ) as client:
                resp = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(f"Таймаут ответа LLM ({self._s.llm_timeout_seconds} с)") from exc
        except httpx.TransportError as exc:
            raise LLMNetworkError(f"Сетевая ошибка: {type(exc).__name__}") from exc

        status = resp.status_code
        # Ошибки авторизации и запроса не повторяются, временные серверные сбои — повторяются.
        if status in (401, 403):
            raise LLMAuthError(f"LLM отклонила учётные данные (HTTP {status})")
        if status == 429 or status >= 500:
            raise LLMServerError(f"Сбой на стороне LLM (HTTP {status})")
        if status >= 400:
            raise LLMRequestError(f"LLM отклонила запрос (HTTP {status})")

        try:
            # Извлекаем необходимые поля; неверный формат превращаем в типизированную ошибку.
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMBadResponseError("Неожиданная структура ответа LLM") from exc
        if not isinstance(text, str):
            raise LLMBadResponseError("Содержимое ответа LLM не является строкой")

        return LLMResult(
            text=text,
            model=str(data.get("model", self._s.llm_model)),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )
