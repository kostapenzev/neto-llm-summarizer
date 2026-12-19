"""Общие типы ошибок приложения (без зависимости от FastAPI)."""


class InputValidationError(Exception):
    """Входные данные не прошли бизнес-валидацию -> HTTP 422."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


class UpstreamError(Exception):
    """Внешняя модель недоступна или вернула непригодный ответ."""

    code = "llm_unavailable"
    status_code = 503
    retryable = False
