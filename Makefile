.PHONY: install run lint format test demo

install:
	python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt

run:
	uvicorn app.main:app --reload

lint:
	ruff check . && ruff format --check .

format:
	ruff check . --fix && ruff format .

test:
	pytest --cov=app --cov-report=term-missing

demo:
	bash scripts/demo.sh
