.PHONY: up down run run-stable worker worker-solo worker-site migrate test lint
export PYTHONUTF8 := 1
up:      ; docker compose up -d db
down:    ; docker compose down
migrate: ; uv run python manage.py migrate
run:     ; uv run uvicorn config.asgi:application --reload --port 8000
run-stable: ; uv run uvicorn config.asgi:application --port 8000
worker:      ; uv run celery -A config worker -Q leads -P threads -c 2 -B -l info
worker-solo: ; uv run celery -A config worker -Q leads -P solo -B -l info
worker-site: ; uv run celery -A config worker -Q site -P threads -c 2 -l info
test:    ; uv run pytest -q
lint:    ; uv run ruff check . --fix && uv run ruff format .
