"""Локальный OpenAI-совместимый mock для демо без реального ключа.

Запуск: uvicorn scripts.mock_llm_server:app --port 9001
Задержка ответа (имитация реальной модели): MOCK_DELAY_SECONDS (по умолчанию 1.0).
"""

import asyncio
import os
import re

from fastapi import FastAPI, Header, HTTPException, Request

app = FastAPI(title="mock-llm")
# Задержка позволяет в демо наблюдать время ответа и преимущество кеша.
DELAY = float(os.getenv("MOCK_DELAY_SECONDS", "1.0"))


@app.post("/v1/chat/completions")
async def chat(request: Request, authorization: str | None = Header(default=None)):
    # Mock сохраняет базовые проверки авторизации и форматирует ответ как chat/completions.
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "ключ API не передан")
    body = await request.json()
    user = body["messages"][-1]["content"]
    text = re.search(r"<text>\n(.*)\n</text>", user, re.S).group(1)
    first = re.split(r"(?<=[.!?])\s+", text.strip())[:2]
    await asyncio.sleep(DELAY)
    return {
        "model": body.get("model", "mock-model"),
        "choices": [
            {"message": {"role": "assistant", "content": "Краткое содержание: " + " ".join(first)}}
        ],
        "usage": {"prompt_tokens": len(text) // 4, "completion_tokens": 30},
    }
