"""Общие типы ошибок приложения (без зависимости от FastAPI)."""


class InputValidationError(Exception):
    """Входные данные не прошли бизнес-валидацию -> HTTP 422."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        # Эти поля используются HTTP-обработчиком для единого формата ошибки.
        self.message = message
        self.field = field


# Общая базовая ошибка внешнего провайдера с метаданными HTTP-ответа.
class UpstreamError(Exception):
    """Внешняя модель недоступна или вернула непригодный ответ."""

    code = "llm_unavailable"
    status_code = 503
    retryable = False
