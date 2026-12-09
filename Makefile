.PHONY: install run lint format typecheck test cov check docker-build docker-up

install:
	pip install -e ".[dev]"
	pre-commit install

run:
	uvicorn app.main:app --reload

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

typecheck:
	mypy

test:
	pytest -q

cov:
	pytest --cov=app --cov-report=term-missing --cov-fail-under=90

check: lint typecheck cov

docker-build:
	docker build -t task-scheduler-api .

docker-up:
	docker compose up --build
