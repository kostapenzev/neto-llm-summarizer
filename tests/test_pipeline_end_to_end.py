"""Сквозные сценарии: настоящий LLMClient + имитация сети (MockTransport)."""

import httpx
from fastapi.testclient import TestClient

from app.llm.client import LLMClient
from app.main import create_app
from tests.conftest import LONG_TEXT, make_settings


# Собирает приложение с реальным клиентом и подменённым сетевым транспортом.
def build(handler, **settings_kw):
    s = make_settings(**settings_kw)

    async def no_sleep(_):
        return None

    client = LLMClient(s, transport=httpx.MockTransport(handler), sleep=no_sleep)
    return TestClient(create_app(s, client))


def test_markdown_answer_is_cleaned():
    raw = (
        "**Краткое содержание:** - Python удобен для чтения.\n"
        "- В комплекте большая библиотека. Лишнее третье предложение."
    )
    tc = build(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": raw}}]}))
    body = tc.post("/summarize", json={"text": LONG_TEXT, "max_sentences": 2}).json()
    assert body["summary"] == "Python удобен для чтения. В комплекте большая библиотека."


def test_network_down_gives_fallback():
    def handler(req):
        raise httpx.ConnectError("сеть отключена", request=req)

    body = build(handler).post("/summarize", json={"text": LONG_TEXT}).json()
    assert body["source"] == "fallback" and body["degraded"] is True


def test_disabled_key_gives_fallback():
    r = build(lambda req: httpx.Response(401)).post("/summarize", json={"text": LONG_TEXT})
    assert r.status_code == 200 and r.json()["source"] == "fallback"


def test_missing_key_gives_fallback():
    tc = build(lambda req: httpx.Response(500), llm_api_key=None)
    r = tc.post("/summarize", json={"text": LONG_TEXT})
    assert r.status_code == 200 and r.json()["source"] == "fallback"


def test_empty_model_answer_gives_fallback():
    tc = build(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}))
    assert tc.post("/summarize", json={"text": LONG_TEXT}).json()["source"] == "fallback"
