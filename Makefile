# Common developer commands. Requires: Docker, uv, Node 20+.
.PHONY: setup services backend frontend migrate test lint typecheck api-types check e2e evals tracing stack

setup:            ## Install all dependencies and prepare .env
	test -f backend/.env || cp backend/.env.example backend/.env
	test -f frontend/.env || cp frontend/.env.example frontend/.env
	cd backend && uv sync
	cd frontend && npm ci

services:         ## Start PostgreSQL and Redis
	docker compose up -d postgres redis

migrate:          ## Apply database migrations
	cd backend && uv run alembic upgrade head

backend:          ## Run the API with reload on :8000
	cd backend && uv run uvicorn app.main:app --reload --port 8000

frontend:         ## Run the SPA on :5173 (proxies /api to :8000)
	cd frontend && npm run dev

api-types:        ## Regenerate the TypeScript API client from the backend schema
	cd backend && PYTHONPATH=. uv run python scripts/export_openapi.py ../frontend/openapi.json
	cd frontend && npm run gen:api

test:
	cd backend && uv run pytest -q
	cd frontend && npm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .

typecheck:
	cd backend && uv run mypy app
	cd frontend && npm run typecheck

check: lint typecheck test

e2e:              ## Browser end-to-end tests (needs `make services`; offline scripted LLM)
	cd frontend && npx playwright test

evals:            ## Model evals against the configured LLM (real calls, costs money)
	cd backend && uv run python -m app.evals

tracing:          ## Local Jaeger: UI on :16686; set OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
	docker compose --profile tracing up -d jaeger

stack:            ## Full production-like stack on http://localhost:8080
	docker compose --profile full up -d --build
