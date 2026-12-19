# LLM Summarizer

Production-like HTTP-сервис суммаризации текста на базе LLM (FastAPI). Работает с любым
OpenAI-совместимым API (OpenAI, OpenRouter, vLLM, Ollama…). Если модель недоступна — отдаёт
fallback-ответ вместо ошибки.

## Сценарий

**Вход:** текст (20 – 20 000 символов), `max_sentences` (1–10), `language` (`auto|ru|en`).
**Выход:** краткое изложение + метаданные (источник ответа, признак деградации, задержка, `request_id`).

```
клиент → API (валидация) → сервис (кеш → промпт → LLM → пост-обработка) → ответ
                                         └── ошибка LLM → fallback (первые N предложений)
```

## Структура

```
app/
├── main.py                 # сборка приложения, middleware (request_id, логи), обработчики ошибок
├── errors.py               # InputValidationError, UpstreamError
├── logging_config.py       # JSON / text логи, request_id через contextvar
├── api/                    # HTTP-слой: routes.py, schemas.py (Pydantic)
├── services/               # бизнес-логика: summarizer.py (пайплайн), cache.py (TTL-кеш)
├── llm/                    # LLM-модуль: prompts.py, client.py (таймауты, ретраи), errors.py
├── postprocess/            # cleaner.py (проверка и очистка ответа, fallback), text.py
└── config/                 # settings.py (env), profiles.py (dev/prod)
tests/                      # pytest (71 тест, покрытие ~99%)
scripts/                    # mock_llm_server.py, demo.sh
.github/workflows/ci.yml    # CI: lint + tests + проверка зависимостей
```

Текст пользователя перед вставкой в промпт экранируется (`<`, `>`, `&`), поэтому он не может закрыть тег
`<text>` и выйти из области данных. Слои изолированы: API ничего не знает о LLM, сервис — о HTTP, LLM-клиент — о бизнес-логике.

## Быстрый старт

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                  # впишите LLM_API_KEY
uvicorn app.main:app --reload                         # <-- запуск одной командой
```

Swagger UI (только в профиле `dev`): http://localhost:8000/docs
(описания эндпоинтов, кодов ответов и полей — на русском; сам интерфейс Swagger UI, например кнопки
«Try it out» и «Execute», остаётся на английском: он не локализуется)

**Без ключа** сервис тоже стартует — все запросы получат fallback. Для демо без реального ключа:
`bash scripts/demo.sh` (поднимает mock-LLM и прогоняет все сценарии).

## API

### `POST /summarize`

```bash
curl -X POST localhost:8000/summarize -H 'Content-Type: application/json' -d '{
  "text": "Python — это высокоуровневый язык программирования. Он делает упор на читаемость кода. Он поддерживает несколько парадигм.",
  "max_sentences": 2,
  "language": "auto"
}'
```

**200 — успех**
```json
{"summary": "Python — высокоуровневый язык с упором на читаемость кода.",
 "source": "llm", "cached": false, "degraded": false, "model": "gpt-4o-mini",
 "latency_ms": 1044, "request_id": "a4c7a7d9e871483f", "warning": null}
```

**200 — fallback** (LLM недоступна / нет ключа / ключ отключён / пустой ответ модели)
```json
{"summary": "Python — это высокоуровневый язык программирования. Он делает упор на читаемость кода.",
 "source": "fallback", "degraded": true, "model": null,
 "warning": "LLM недоступна: возвращён экстрактивный пересказ (первые предложения).", "...": "..."}
```

**422 — ошибка валидации**
```json
{"error": {"code": "validation_error", "message": "Текст должен содержать не менее 20 символов",
           "details": [{"field": "text", "message": "Текст должен содержать не менее 20 символов"}],
           "request_id": "5bc3af7e92e545d6"}}
```

| Код | Когда |
|-----|-------|
| 200 | успех (`source`: `llm` / `cache` / `fallback`) |
| 422 | невалидный вход (нет поля, длина, диапазон, лишние поля, битый JSON) |
| 502 | LLM вернула непригодный ответ и `FALLBACK_ENABLED=false` |
| 503 | LLM недоступна и `FALLBACK_ENABLED=false` |
| 500 | непредвиденная ошибка (детали только в логах) |

Все ошибки имеют единый формат `{"error": {code, message, details, request_id}}`; `message` и `details[].message` — на русском,
`code` — машинный идентификатор (`validation_error`, `llm_unavailable`, `llm_invalid_output`, `internal_error`, `http_error`).
Заголовок `X-Request-ID` принимается от клиента или генерируется, возвращается в ответе и во всех логах.

### `GET /health` → `{"status": "ok", "env": "dev", "llm_configured": true}`

## Обработка ошибок

| Ситуация | Поведение |
|----------|-----------|
| Невалидный вход | 422, до LLM дело не доходит |
| Таймаут / сетевая ошибка / 429 / 5xx | ретраи с экспоненциальным backoff (`LLM_MAX_RETRIES`), затем fallback |
| 401/403 (ключ отключён), прочие 4xx, битая структура ответа | без ретраев, сразу fallback |
| Нет `LLM_API_KEY` | без сетевого вызова, сразу fallback |
| Пустой/слишком короткий ответ модели | fallback |
| `FALLBACK_ENABLED=false` | вместо fallback — 503/502 |

Fallback — экстрактивный: первые N предложений исходного текста. Он **не кешируется**,
поэтому после восстановления модели клиенты сразу получают настоящий ответ.

## Пост-обработка

Удаляются markdown-разметка, маркеры списков, преамбулы («Краткое содержание:», «Вот краткое содержание:», а также англоязычные вроде «Summary:»),
кавычки-обёртки, лишние пробелы; результат обрезается до `max_sentences` и `OUTPUT_MAX_CHARS`;
пустой ответ → ошибка → fallback.

## Кеш

In-memory TTL-кеш. Ключ = `sha256(версия промпта, модель, нормализованный текст, max_sentences, language)`,
поэтому разные параметры не смешиваются, а отличия в пробелах/переносах строк кеш не ломают.
TTL — `CACHE_TTL_SECONDS`, лимит — `CACHE_MAX_ENTRIES` (вытеснение самых старых, ленивое удаление
просроченных). Логируются `cache_hit` / `cache_miss`. Для нескольких инстансов замените `TTLCache`
на Redis с тем же интерфейсом `get/set`.

## Логирование

Логгер `app.*`, формат JSON в `prod` и читаемый текст в `dev`. Ключевые события:
`request_received`, `summarize_request`, `cache_hit|cache_miss`, `prompt_built`,
`llm_response_received`, `llm_call_failed` (WARNING, с номером попытки), `llm_pipeline_failed` (ERROR),
`fallback_used`, `summary_ready`, `validation_failed`, `request_completed`.
Каждая строка содержит `request_id`, поэтому сценарий запроса восстанавливается по логам
(пример — `docs/DEMO_RUN.txt`). Тексты пользователей и API-ключ в INFO-логи не попадают;
текст пользователя и промпт не логируются ни на одном уровне, включая DEBUG: пишутся только метаданные
(длины, версия промпта, префикс ключа кеша).

## Конфигурация и секреты

Все настройки — переменные окружения (см. `.env.example`), хардкода URL/ключей/таймаутов нет.
`APP_ENV=dev|prod` выбирает профиль (`app/config/profiles.py`): `dev` — DEBUG, текстовые логи,
Swagger включён; `prod` — INFO, JSON-логи, Swagger выключен. Явно заданная переменная
всегда приоритетнее профиля. `.env` в `.gitignore`, в репозитории только `.env.example`.
В CI ключ не нужен — тесты полностью изолированы от сети.

## Разработка

```bash
make lint      # ruff check + ruff format --check
make test      # pytest + coverage
make demo      # сквозное демо с mock-LLM
```

CI (`.github/workflows/ci.yml`): lint → установка зависимостей + `pip check` + smoke-импорт приложения →
pytest на Python 3.11 и 3.12. Запускается на push в `main` и на каждый Pull Request.

## Ограничения

- Кеш в памяти процесса (не разделяется между воркерами).
- Разбиение на предложения регулярное — аббревиатуры («т.е.», «Mr.») могут считаться концом предложения.
- Нет защиты от одновременных одинаковых запросов (cache stampede) и rate limiting.
