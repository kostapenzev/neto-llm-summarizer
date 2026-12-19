import json
import logging

from app.logging_config import JsonFormatter, request_id_ctx


# Проверяем сериализацию стандартных полей, контекста запроса и пользовательских метаданных.
def test_json_formatter_outputs_structured_record():
    record = logging.LogRecord("app.x", logging.INFO, __file__, 1, "cache_hit", (), None)
    record.cache_key = "abc"
    token = request_id_ctx.set("rid-1")
    try:
        data = json.loads(JsonFormatter().format(record))
    finally:
        request_id_ctx.reset(token)
    assert data["event"] == "cache_hit"
    assert data["level"] == "INFO"
    assert data["request_id"] == "rid-1"
    assert data["cache_key"] == "abc"
    assert "ts" in data
