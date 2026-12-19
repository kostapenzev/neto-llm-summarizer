"""Пост-обработка ответа модели: проверка, очистка, приведение к ожидаемому формату."""

from __future__ import annotations

import html
import re

from app.errors import UpstreamError
from app.postprocess.text import normalize_whitespace, split_sentences, truncate


class InvalidLLMOutputError(UpstreamError):
    code = "llm_invalid_output"
    status_code = 502


_PREAMBLE = re.compile(
    r"^\s*(?:here(?:'s| is)[^:\n]{0,40}|summary|tl;dr|резюме|краткое содержание|вот[^:\n]{0,40})"
    r"\s*:\s*",
    re.IGNORECASE,
)
_LIST_MARKER = re.compile(r"^\s*(?:#{1,6}\s+|[-*•]\s+|\d+[.)]\s+)")


def clean_summary(raw: object, *, max_sentences: int, max_chars: int, min_chars: int) -> str:
    """Возвращает очищенную суммаризацию или бросает InvalidLLMOutputError."""
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidLLMOutputError("Модель вернула пустой ответ")

    # Модель могла повторить экранирование из промпта; восстановим исходные символы.
    text = html.unescape(raw.replace("\r", ""))
    text = re.sub(r"```[a-zA-Z]*", "", text)
    lines = [_LIST_MARKER.sub("", line).strip() for line in text.split("\n")]
    text = " ".join(line for line in lines if line)
    text = re.sub(r"(\*\*|__|`)", "", text)
    text = _PREAMBLE.sub("", text, count=1)
    text = _LIST_MARKER.sub("", text, count=1)  # маркер списка после преамбулы
    text = normalize_whitespace(text).strip('"“”«»').strip()

    sentences = split_sentences(text)
    # Ограничения применяются после очистки форматирования модели.
    text = " ".join(sentences[:max_sentences])
    text = truncate(text, max_chars)

    if len(text) < min_chars:
        raise InvalidLLMOutputError("Ответ модели слишком короткий после очистки")
    return text


def fallback_summary(source: str, *, max_sentences: int, max_chars: int) -> str:
    """Экстрактивная суммаризация без LLM: первые N предложений исходного текста."""
    # Резервный режим выбирает готовые предложения исходника, не вызывая модель.
    sentences = split_sentences(normalize_whitespace(source))
    return truncate(" ".join(sentences[:max_sentences]), max_chars)
