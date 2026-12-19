# feat: LLM-сервис суммаризации (FastAPI) с fallback, кешем, логированием и CI

## Цель изменений
Реализовать production-like сервис, обрабатывающий сценарий «суммаризация текста» через LLM:
чёткое разделение слоёв, устойчивость к сбоям внешней модели, кеширование, структурированные
логи, конфигурация через окружение без секретов в репозитории и CI.

## Архитектура
```
POST /summarize → api (Pydantic + длина) → services.SummarizerService
                                             ├─ TTLCache (ключ: промпт-версия+модель+текст+параметры)
                                             ├─ llm.prompts → llm.LLMClient (timeout, retry+backoff)
                                             ├─ postprocess.clean_summary
                                             └─ при UpstreamError → fallback (первые N предложений)
```
- **api/** — HTTP-слой, схемы, единый формат ошибок (422/500/503/502).
- **services/** — пайплайн и кеш; не зависит от FastAPI.
- **llm/** — промпт (system+user, защита от prompt injection через `<text>`), клиент, типизированные ошибки с флагом `retryable`.
- **postprocess/** — очистка и валидация ответа модели, экстрактивный fallback.
- **config/** — pydantic-settings, профили dev/prod, без хардкода.
- **logging_config** — JSON/text логи с `request_id`.

## Основные компоненты
Эндпоинты `POST /summarize`, `GET /health`; LLM-клиент с ретраями; TTL-кеш с логами hit/miss;
middleware `X-Request-ID`; CI (ruff + pytest 3.11/3.12 + `pip check` + smoke-импорт); 65 тестов (~99% покрытия);
mock-LLM и demo-скрипт; README, TESTING.md, `.env.example`.

## Чек-лист самопроверки
- [x] Сервис запускается одной командой (`uvicorn app.main:app`), README содержит полную инструкцию
- [x] Структура проекта логична (api / services / llm / postprocess / config / tests)
- [x] Валидация входных данных → 422 с понятным телом ошибки
- [x] Таймауты, ретраи с backoff, fallback при недоступности LLM; устойчивость к отключению сети
- [x] Кеш: корректный ключ, TTL, логи cache hit/miss, повтор быстрее
- [x] Логируются приём запроса, промпт, ответ модели, ошибки; уровни INFO/WARNING/ERROR; JSON-формат
- [x] Настройки через переменные окружения, профили dev/prod
- [x] `.env` в `.gitignore`, есть `.env.example`, секретов в коде и логах нет
- [x] CI настроен (lint, тесты, проверка зависимостей), локально lint и тесты проходят
- [x] README с описанием, API, примерами запросов/ответов
- [x] Сценарии проверены: успех / ошибка ввода / fallback / cache hit (см. TESTING.md, docs/DEMO_RUN.txt)
