"""Простой in-memory TTL-кеш (для production замените на Redis, интерфейс тот же)."""

from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any


def make_cache_key(**parts: Any) -> str:
    """Ключ = sha256 от канонического JSON всех параметров, влияющих на результат."""
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class TTLCache:
    def __init__(
        self, ttl_seconds: float, max_entries: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl = ttl_seconds
        self._max = max_entries
        self._clock = clock
        self._data: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str) -> Any | None:
        item = self._data.get(key)
        if item is None:
            return None
        expires_at, value = item
        if self._clock() >= expires_at:
            del self._data[key]  # ленивое удаление устаревшей записи
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        if key in self._data:
            del self._data[key]  # обновление: освобождаем свой слот, чужие записи не трогаем
        elif len(self._data) >= self._max:
            self.purge_expired()
        while len(self._data) >= self._max:
            self._data.popitem(last=False)  # вытеснение самой старой (только для нового ключа)
        self._data[key] = (self._clock() + self._ttl, value)  # вставка в конец = самая свежая

    def purge_expired(self) -> int:
        now = self._clock()
        expired = [k for k, (exp, _) in self._data.items() if now >= exp]
        for k in expired:
            del self._data[k]
        return len(expired)

    def __len__(self) -> int:
        return len(self._data)
