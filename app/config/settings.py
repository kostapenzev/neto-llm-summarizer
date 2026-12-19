"""Конфигурация сервиса: только переменные окружения / .env, без хардкода."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config.profiles import PROFILES


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "prod"] = "dev"

    # Параметры LLM
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.groq.com/openai/v1/"
    llm_model: str = "openai/gpt-oss-120b"
    llm_timeout_seconds: float = Field(20.0, gt=0)
    llm_max_retries: int = Field(2, ge=0, le=5)
    llm_retry_backoff_seconds: float = Field(0.5, ge=0)
    llm_max_output_tokens: int = Field(400, gt=0)
    llm_temperature: float = Field(0.2, ge=0, le=2)

    # Валидация входа / выхода
    input_min_chars: int = Field(20, ge=1)
    input_max_chars: int = Field(20000, ge=1)
    output_min_chars: int = Field(10, ge=1)
    output_max_chars: int = Field(2000, ge=1)

    # Кеш
    cache_enabled: bool = True
    cache_ttl_seconds: float = Field(300.0, gt=0)
    cache_max_entries: int = Field(1000, ge=1)

    # Резервный ответ (fallback)
    fallback_enabled: bool = True

    # Логи / документация (значения по умолчанию задаёт профиль)
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"
    docs_enabled: bool = False

    @model_validator(mode="after")
    def _apply_profile(self) -> Settings:
        # Значения профиля заполняют только поля, не заданные явно в окружении.
        for name, value in PROFILES[self.app_env].items():
            if name not in self.model_fields_set:
                setattr(self, name, value)
        return self

    @property
    def has_api_key(self) -> bool:
        # Пустой после удаления пробелов ключ не считается настроенным.
        return bool(self.llm_api_key and self.llm_api_key.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    # Кешируем настройки, чтобы все компоненты приложения использовали один экземпляр.
    return Settings()
