"""Профили конфигурации. Применяются только к полям, которые НЕ заданы через env/.env."""

from typing import Any

# Профиль задаёт безопасные значения по умолчанию для каждого окружения.
PROFILES: dict[str, dict[str, Any]] = {
    "dev": {
        "log_level": "DEBUG",
        "log_format": "text",
        "docs_enabled": True,
        "llm_max_retries": 1,
    },
    "prod": {
        "log_level": "INFO",
        "log_format": "json",
        "docs_enabled": False,
    },
}
