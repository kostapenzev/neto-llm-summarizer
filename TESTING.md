# Тестирование и подтверждение работоспособности

Проверено: `ruff check .` ✅, `ruff format --check .` ✅, `pytest` → **71 passed**, покрытие **~99%**.
Сквозной прогон на реально запущенном сервисе с mock-LLM — `docs/DEMO_RUN.txt`
(воспроизводится командой `bash scripts/demo.sh`).

## Сценарии

| # | Сценарий | Ожидание | Результат | Где проверено |
|---|----------|----------|-----------|---------------|
| 1 | Валидный запрос | 200, `source=llm` | ✅ 200, 1044 мс | `test_valid_request_returns_summary`, demo №1 |
| 2 | Некорректный ввод (пусто, короткий, длинный, пробелы, `max_sentences` вне 1–10, лишнее поле, неверный `language`, битый JSON) | 422 `validation_error`, LLM не вызывается | ✅ | `test_invalid_input_returns_422` (10 кейсов), demo №3–4 |
| 3 | Сеть недоступна / таймаут | 3 попытки с backoff → 200 `source=fallback` | ✅ 3 попытки, 989 мс | `test_network_down_gives_fallback`, `test_timeout_is_retried_then_raised`, demo №5 |
| 4 | Ключ отключён (401) | без ретраев → fallback | ✅ | `test_auth_error_is_not_retried`, `test_disabled_key_gives_fallback` |
| 5 | Ключ не задан | без сетевого вызова → fallback | ✅ | `test_missing_key_*` |
| 6 | 503/429 → затем 200 | ретрай, успех | ✅ | `test_5xx_then_success_recovers` |
| 7 | Повторный запрос (кеш) | `source=cache`, быстрее, лог `cache_hit` | ✅ 1044 мс → 1 мс | `test_repeat_request_hits_cache`, demo №2 |
| 8 | TTL и вытеснение | запись истекает через TTL | ✅ | `test_ttl_expiry`, `test_max_entries_evicts_oldest` |
| 9 | Разные параметры не делят кеш; fallback не кешируется | ✅ | ✅ | `test_different_params_*`, `test_fallback_is_not_cached` |
| 10 | `FALLBACK_ENABLED=false` | 503 | ✅ | `test_fallback_disabled_returns_503` |
| 11 | Непредвиденная ошибка | 500, без утечки деталей | ✅ | `test_unexpected_exception_returns_500` |
| 12 | Логи: этапы, `request_id`, JSON, ключ не логируется | ✅ | ✅ | `test_key_stages_are_logged`, `test_logging.py`, `test_api_key_never_logged` |
| 13 | Пост-обработка (markdown, преамбулы, лимиты) | ✅ | ✅ | `tests/test_postprocess.py` |
| 14 | Профили dev/prod, приоритет env над профилем | ✅ | ✅ | `test_prod_profile_hides_docs_and_uses_json_logs` |
| 15 | Текст со вставкой `</text>` не выходит за границу промпта | один `<text>` и один `</text>`, спецсимволы экранированы | ✅ | `test_prompt_cannot_break_out_of_text_boundary` |
| 16 | Текст пользователя не попадает в логи даже на DEBUG | ✅ | ✅ | `test_user_text_is_never_logged_even_at_debug` |
| 17 | Обновление существующего ключа кеша не вытесняет чужие записи | ✅ | ✅ | `test_updating_existing_key_does_not_evict_other_entries` |

## Скриншоты / видео

Чтобы воспроизвести результаты: запустите `bash scripts/demo.sh` и сделайте скриншот терминала (или запишите экран).
Сохраните в `docs/screenshots/`. Дополнительно можно сохранить скриншот зелёного CI на вкладке Actions.

## Скриншоты
![Успех](docs/screenshots/01-success.png)
![Cache hit](docs/screenshots/02-cache-hit.png)
![Ошибка 422](docs/screenshots/03-validation-422.png)
![Fallback](docs/screenshots/04-fallback.png)
![Логи](docs/screenshots/05-logs.png)
![CI](docs/screenshots/06-ci-green.png)
![Swagger UI](docs/screenshots/07-swagger.png)
![Fallback 503](docs/screenshots/08-fallback-disabled-503.png)
