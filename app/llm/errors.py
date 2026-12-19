"""Типизированные ошибки LLM-модуля."""

from app.errors import UpstreamError


class LLMError(UpstreamError):
    pass


class LLMNotConfiguredError(LLMError):
    """Не задан API-ключ."""


class LLMAuthError(LLMError):
    """401/403: ключ отключён или неверен. Ретраи бессмысленны."""


class LLMRequestError(LLMError):
    """Прочие 4xx: запрос отклонён моделью. Ретраи бессмысленны."""


class LLMBadResponseError(LLMError):
    """Ответ получен, но структура неожиданная."""


class LLMTimeoutError(LLMError):
    retryable = True


class LLMNetworkError(LLMError):
    retryable = True


class LLMServerError(LLMError):
    """429 / 5xx."""

    retryable = True
