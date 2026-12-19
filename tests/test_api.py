import logging

import pytest

from app.errors import UpstreamError
from app.llm.errors import LLMTimeoutError
from tests.conftest import LONG_TEXT, FakeLLM

URL = "/summarize"


# Проверки контракта HTTP API: здоровье сервиса и штатный ответ.
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_valid_request_returns_summary(client, fake_llm):
    r = client.post(URL, json={"text": LONG_TEXT, "max_sentences": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "llm"
    assert body["cached"] is False
    assert body["degraded"] is False
    assert body["summary"].startswith("Python")
    assert body["request_id"] == r.headers["X-Request-ID"]
    assert fake_llm.calls == 1


@pytest.mark.parametrize(
    "payload",
    [
        {},  # нет text
        {"text": ""},
        {"text": "short"},  # короче INPUT_MIN_CHARS
        {"text": "   " * 20},  # только пробелы
        {"text": "x" * 20001},  # длиннее INPUT_MAX_CHARS
        {"text": LONG_TEXT, "max_sentences": 0},
        {"text": LONG_TEXT, "max_sentences": 99},
        {"text": LONG_TEXT, "language": "klingon"},
        {"text": LONG_TEXT, "unknown_field": 1},
        {"text": 123},
    ],
)
# Некорректные данные отклоняются до вызова внешней модели.
def test_invalid_input_returns_422(client, fake_llm, payload):
    r = client.post(URL, json=payload)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert err["request_id"]
    assert fake_llm.calls == 0  # до LLM дело не дошло


def test_malformed_json_returns_422(client):
    r = client.post(URL, content="{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_unknown_route_uses_error_envelope(client):
    r = client.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "http_error"
    assert r.json()["error"]["message"] == "Ресурс не найден"


def test_validation_messages_are_in_russian(client):
    r = client.post(URL, json={"text": LONG_TEXT, "max_sentences": 50, "foo": 1, "language": "de"})
    messages = {d["field"]: d["message"] for d in r.json()["error"]["details"]}
    assert messages["max_sentences"] == "Значение должно быть не больше 10"
    assert messages["foo"] == "Лишнее поле не допускается"
    assert messages["language"].startswith("Недопустимое значение")
    assert client.post(URL, json={}).json()["error"]["details"][0]["message"] == (
        "Обязательное поле отсутствует"
    )


def test_llm_failure_returns_fallback(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(settings, FakeLLM(error=LLMTimeoutError("таймаут")))
    r = TestClient(app).post(URL, json={"text": LONG_TEXT, "max_sentences": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "fallback"
    assert body["degraded"] is True
    assert body["summary"] == (
        "Python — это высокоуровневый язык программирования. Он делает упор на читаемость кода."
    )
    assert body["warning"]


def test_fallback_disabled_returns_503():
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.conftest import make_settings

    s = make_settings(fallback_enabled=False)
    app = create_app(s, FakeLLM(error=UpstreamError("сбой")))
    r = TestClient(app).post(URL, json={"text": LONG_TEXT})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "llm_unavailable"


def test_unexpected_exception_returns_500():
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.conftest import make_settings

    app = create_app(make_settings(), FakeLLM(error=RuntimeError("баг")))
    r = TestClient(app).post(URL, json={"text": LONG_TEXT})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "баг" not in r.text  # внутренности не утекают наружу


def test_request_id_is_propagated(client):
    r = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["X-Request-ID"] == "abc-123"


def test_key_stages_are_logged(client, caplog):
    with caplog.at_level(logging.INFO):
        client.post(URL, json={"text": LONG_TEXT})
    events = [rec.getMessage() for rec in caplog.records]
    for expected in (
        "request_received",
        "summarize_request",
        "cache_miss",
        "prompt_built",
        "summary_ready",
        "request_completed",
    ):
        assert expected in events


def test_prod_profile_hides_docs_and_uses_json_logs():
    from app.config.settings import Settings

    s = Settings(_env_file=None, app_env="prod", llm_api_key="k")
    assert s.docs_enabled is False
    assert s.log_format == "json"
    assert s.log_level == "INFO"
    dev = Settings(_env_file=None, app_env="dev")
    assert dev.docs_enabled is True and dev.log_level == "DEBUG"
    # явная переменная имеет приоритет над профилем
    assert Settings(_env_file=None, app_env="dev", log_level="ERROR").log_level == "ERROR"


def test_openapi_is_documented_in_russian(client):
    spec = client.get("/openapi.json").json()
    post = spec["paths"]["/summarize"]["post"]
    assert post["summary"] == "Суммаризация текста"
    assert post["tags"] == ["Суммаризация"]
    assert set(post["responses"]) == {"200", "422", "500", "502", "503"}
    for code, resp in post["responses"].items():
        assert any("а" <= ch.lower() <= "я" for ch in resp["description"]), code
    # автоматические английские подписи FastAPI не должны просачиваться
    raw = client.get("/openapi.json").text
    for english in ("Successful Response", "Validation Error", "Unprocessable"):
        assert english not in raw
    props = spec["components"]["schemas"]["SummarizeResponse"]["properties"]
    assert all(p.get("description") for p in props.values())


def test_user_text_is_never_logged_even_at_debug(caplog):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.conftest import make_settings

    secret = "паспорт 4510 123456 и карта 4111 1111 1111 1111"
    settings = make_settings(app_env="dev", log_level="DEBUG")
    client = TestClient(create_app(settings, FakeLLM()))
    with caplog.at_level(logging.DEBUG):
        r = client.post(URL, json={"text": f"Конфиденциально: {secret}. Ещё немного текста."})
    assert r.status_code == 200
    for record in caplog.records:
        assert "4510" not in str(record.__dict__) and "4111" not in str(record.__dict__)
    events = {rec.getMessage() for rec in caplog.records}
    assert "prompt_full" not in events
    built = next(rec for rec in caplog.records if rec.getMessage() == "prompt_built")
    assert built.prompt_chars > built.input_chars  # метаданные о промпте логируются
