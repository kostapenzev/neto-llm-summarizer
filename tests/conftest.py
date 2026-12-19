import pytest
from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.llm.client import LLMResult
from app.main import create_app
from app.services.cache import TTLCache

LONG_TEXT = (
    "Python — это высокоуровневый язык программирования. Он делает упор на читаемость кода. "
    "Он поддерживает несколько парадигм программирования. У него большая стандартная библиотека."
)


# Подмена LLM позволяет тестировать API, не выполняя внешних запросов.
class FakeLLM:
    def __init__(self, text="Python — читаемый мультипарадигменный язык.", error=None):
        self.text, self.error, self.calls = text, error, 0

    async def complete(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return LLMResult(text=self.text, model="фейковая-модель")


def make_settings(**overrides) -> Settings:
    # Тесты не читают локальный .env и задают только необходимые настройки.
    base = dict(
        app_env="dev",
        llm_api_key="test-key",
        llm_max_retries=1,
        llm_retry_backoff_seconds=0,
        log_level="INFO",
        log_format="text",
    )
    base.update(overrides)
    return Settings(_env_file=None, **base)


@pytest.fixture
def settings():
    return make_settings()


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def client(settings, fake_llm):
    return TestClient(create_app(settings, fake_llm, TTLCache(300, 100)))
