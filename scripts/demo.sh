#!/usr/bin/env bash
# Демо всех сценариев без реального API-ключа (поднимает mock LLM).
# Запуск:  bash scripts/demo.sh        (venv должен быть активирован)
set -u
cd "$(dirname "$0")/.."
mkdir -p logs
# Запросы демонстрации используют один и тот же пример для проверки кеша.
TEXT='Python — это высокоуровневый язык программирования. Он делает упор на читаемость и простоту кода. Он поддерживает несколько парадигм программирования. У него большая стандартная библиотека.'
# Форматируем JSON и печатаем HTTP-статус с длительностью запроса.
pj() { python -m json.tool --no-ensure-ascii; }
req() { curl -s -w '\nHTTP %{http_code}  time=%{time_total}s\n' -X POST "$1/summarize" -H 'Content-Type: application/json' -d "$2"; }

export APP_ENV=prod LOG_LEVEL=INFO
export LLM_API_KEY=demo-key LLM_BASE_URL=http://127.0.0.1:9001/v1 MOCK_DELAY_SECONDS=1.0
# Поднимаем тестовую модель, основной сервис и отдельный экземпляр с недоступной сетью.
uvicorn scripts.mock_llm_server:app --port 9001 --log-level warning >logs/mock.log 2>&1 &
P1=$!
uvicorn app.main:app --port 8000 --log-level warning >logs/service.log 2>&1 &
P2=$!
# второй экземпляр: «сеть отключена» (на порту 9 никто не слушает)
LLM_BASE_URL=http://127.0.0.1:9/v1 LLM_RETRY_BACKOFF_SECONDS=0.3 LLM_MAX_RETRIES=2 \
  uvicorn app.main:app --port 8001 --log-level warning >logs/service_offline.log 2>&1 &
P3=$!
trap 'kill $P1 $P2 $P3 2>/dev/null' EXIT
for i in $(seq 1 50); do curl -s localhost:8000/health >/dev/null && curl -s localhost:8001/health >/dev/null && break; sleep 0.2; done

echo "=== 1. Корректный запрос -> успешный ответ (source=llm) ==="
req http://localhost:8000 "{\"text\": \"$TEXT\", \"max_sentences\": 2}"
echo; echo "=== 2. Повторный запрос -> cache hit (source=cache, быстрее) ==="
req http://localhost:8000 "{\"text\": \"$TEXT\", \"max_sentences\": 2}"
echo; echo "=== 3. Ошибка ввода: слишком короткий текст -> 422 ==="
req http://localhost:8000 '{"text": "short"}'
echo; echo "=== 4. Ошибка ввода: неверный max_sentences и лишнее поле -> 422 ==="
req http://localhost:8000 "{\"text\": \"$TEXT\", \"max_sentences\": 50, \"foo\": 1}"
echo; echo "=== 5. Сбой внешнего вызова (сеть недоступна) -> fallback, 200 ==="
req http://localhost:8001 "{\"text\": \"$TEXT\", \"max_sentences\": 2}"
echo; echo "=== 6. Структурированные логи (JSON), основной экземпляр ==="
cat logs/service.log
echo; echo "=== 7. Логи экземпляра с недоступной сетью (ретраи + fallback) ==="
cat logs/service_offline.log
