"""Общие текстовые утилиты."""

from __future__ import annotations

import re

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")


def split_sentences(text: str) -> list[str]:
    """Простое разбиение на предложения (аббревиатуры обрабатываются грубо)."""
    return [s.strip() for s in _SENT_SPLIT.split(text.strip()) if s.strip()]


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(limit - 1, 1)].rstrip() + "…"


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
