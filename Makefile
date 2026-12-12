.PHONY: up down run run-stable migrate test lint
export PYTHONUTF8 := 1
up:      ; docker compose up -d db
down:    ; docker compose down
migrate: ; uv run python manage.py migrate
run:     ; uv run uvicorn config.asgi:application --reload --port 8000
run-stable: ; uv run uvicorn config.asgi:application --port 8000
test:    ; uv run pytest -q
lint:    ; uv run ruff check . --fix && uv run ruff format .
