# Mycelium — developer commands. Run `make help` for the list.

SHELL := /bin/bash
API := apps/api
WEB := apps/web

.DEFAULT_GOAL := help
.PHONY: help dev install db db-stop db-reset migrate api web test lint format typecheck types check-types ci

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- run
dev: .env install migrate ## Start Postgres, API (:8000) and web (:5173)
	@echo "→ http://localhost:5173"
	@$(MAKE) -j2 --no-print-directory api web

.env:
	cp .env.example .env

install: ## Install API and web dependencies
	cd $(API) && uv sync
	cd $(WEB) && npm install

db: ## Start Postgres and wait until it is healthy
	docker compose up -d --wait db

db-stop: ## Stop Postgres (data is kept)
	docker compose stop db

db-reset: ## Delete the Postgres volume and start fresh
	docker compose down -v

migrate: db ## Apply Alembic migrations
	cd $(API) && uv run alembic upgrade head

api: ## Run the API with reload
	cd $(API) && uv run uvicorn mycelium.main:app --reload --port 8000

web: ## Run the Vite dev server
	cd $(WEB) && npm run dev

# ---------------------------------------------------------------- quality
test: ## Run all tests
	cd $(API) && uv run pytest
	cd $(WEB) && npm test

lint: ## Lint and format-check both apps
	cd $(API) && uv run ruff check . && uv run ruff format --check .
	cd $(WEB) && npm run lint && npm run format:check

format: ## Auto-format both apps
	cd $(API) && uv run ruff check --fix . && uv run ruff format .
	cd $(WEB) && npm run format

typecheck: ## mypy + tsc
	cd $(API) && uv run mypy
	cd $(WEB) && npm run typecheck

# ---------------------------------------------------------------- API types
types: ## Export OpenAPI from FastAPI and regenerate apps/web/src/api/types.ts
	cd $(API) && uv run python scripts/export_openapi.py openapi.json
	cd $(WEB) && npm run types

check-types: types ## Fail if the generated API types are out of date
	@git diff --exit-code -- $(API)/openapi.json $(WEB)/src/api/types.ts \
		|| (echo "API types are stale: run 'make types' and commit the result." && exit 1)

ci: lint typecheck test check-types ## Everything CI runs
