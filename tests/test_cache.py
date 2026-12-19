import logging

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.cache import TTLCache, make_cache_key
from tests.conftest import LONG_TEXT, FakeLLM, make_settings


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


# Проверки срока жизни и вытеснения записей кеша.
def test_ttl_expiry():
    clock = Clock()
    cache = TTLCache(ttl_seconds=10, max_entries=10, clock=clock)
    cache.set("k", "v")
    assert cache.get("k") == "v"
    clock.now = 10
    assert cache.get("k") is None
    assert len(cache) == 0


def test_max_entries_evicts_oldest():
    cache = TTLCache(ttl_seconds=100, max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("c", 3)
    assert cache.get("a") is None
    assert cache.get("b") == 2 and cache.get("c") == 3


def test_purge_expired():
    clock = Clock()
    cache = TTLCache(5, 10, clock=clock)
    cache.set("a", 1)
    clock.now = 3
    cache.set("b", 2)
    clock.now = 6  # "a" истёк, "b" ещё жив
    assert cache.purge_expired() == 1
    assert cache.get("b") == 2


def test_key_depends_on_all_parameters():
    base = dict(v="v1", model="m", text="t", max_sentences=3, language="auto")
    k = make_cache_key(**base)
    assert k == make_cache_key(**base)
    for field, val in [("model", "m2"), ("text", "t2"), ("max_sentences", 2), ("language", "ru")]:
        assert make_cache_key(**{**base, field: val}) != k


def test_repeat_request_hits_cache(caplog):
    llm = FakeLLM()
    client = TestClient(create_app(make_settings(), llm, TTLCache(300, 100)))
    payload = {"text": LONG_TEXT, "max_sentences": 2}
    with caplog.at_level(logging.INFO):
        first = client.post("/summarize", json=payload).json()
        second = client.post("/summarize", json=payload).json()
    assert first["source"] == "llm" and second["source"] == "cache"
    assert second["cached"] is True and second["summary"] == first["summary"]
    assert llm.calls == 1
    events = [r.getMessage() for r in caplog.records]
    assert "cache_miss" in events and "cache_hit" in events


def test_whitespace_differences_share_cache_entry():
    llm = FakeLLM()
    client = TestClient(create_app(make_settings(), llm, TTLCache(300, 100)))
    client.post("/summarize", json={"text": LONG_TEXT})
    client.post("/summarize", json={"text": "  " + LONG_TEXT.replace(". ", ".\n\n  ") + "  "})
    assert llm.calls == 1


def test_different_params_do_not_share_cache():
    llm = FakeLLM()
    client = TestClient(create_app(make_settings(), llm, TTLCache(300, 100)))
    client.post("/summarize", json={"text": LONG_TEXT, "max_sentences": 1})
    client.post("/summarize", json={"text": LONG_TEXT, "max_sentences": 2})
    assert llm.calls == 2


def test_cache_disabled():
    llm = FakeLLM()
    client = TestClient(create_app(make_settings(cache_enabled=False), llm))
    client.post("/summarize", json={"text": LONG_TEXT})
    client.post("/summarize", json={"text": LONG_TEXT})
    assert llm.calls == 2


def test_fallback_is_not_cached():
    from app.llm.errors import LLMNetworkError

    llm = FakeLLM(error=LLMNetworkError("сеть недоступна"))
    client = TestClient(create_app(make_settings(), llm, TTLCache(300, 100)))
    client.post("/summarize", json={"text": LONG_TEXT})
    llm.error = None  # модель «ожила»
    r = client.post("/summarize", json={"text": LONG_TEXT}).json()
    assert r["source"] == "llm"


def test_updating_existing_key_does_not_evict_other_entries():
    cache = TTLCache(ttl_seconds=100, max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("b", 20)  # обновляем более свежий ключ
    assert len(cache) == 2
    assert cache.get("a") == 1 and cache.get("b") == 20
    cache.set("a", 10)  # обновляем самый старый ключ
    assert len(cache) == 2 and cache.get("b") == 20 and cache.get("a") == 10


def test_update_refreshes_ttl_and_recency():
    clock = Clock()
    cache = TTLCache(ttl_seconds=10, max_entries=2, clock=clock)
    cache.set("a", 1)
    cache.set("b", 2)
    clock.now = 5
    cache.set("a", 11)  # "a" теперь самая свежая, TTL отсчитывается заново
    cache.set("c", 3)  # вытесняется "b", а не "a"
    assert cache.get("b") is None and cache.get("a") == 11 and cache.get("c") == 3
    clock.now = 14
    assert cache.get("a") == 11  # прожила дольше исходных 10 с благодаря обновлению
