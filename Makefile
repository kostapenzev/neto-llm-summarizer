.PHONY: install run lint format test demo

# Создаёт виртуальное окружение и устанавливает зависимости проекта.
install:
	python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt

# Запускает приложение в режиме разработки с автоматической перезагрузкой.
run:
	uvicorn app.main:app --reload

# Проверяет стиль и форматирование файлов без внесения изменений.
lint:
	ruff check . && ruff format --check .

# Применяет автоматические исправления линтера и форматтера.
format:
	ruff check . --fix && ruff format .

# Запускает тесты с отчётом о покрытии приложения.
test:
	pytest --cov=app --cov-report=term-missing

# Выполняет демонстрацию основных сценариев сервиса.
demo:
	bash scripts/demo.sh
