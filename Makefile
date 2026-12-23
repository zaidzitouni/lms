# Short aliases for everyday commands. Run `make help` to list them.
# Every target is a plain command that you can also type yourself.

.DEFAULT_GOAL := help
.PHONY: help doctor up down ps logs storage-setup storage-check reset-data \
        install install-semantic api migrate migration admin seed media-cleanup events-purge db-shell test lint format check \
        web-install web web-build web-test web-lint web-format check-all

BACKEND := cd backend &&
FRONTEND := cd frontend &&

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-15s %s\n", $$1, $$2}'

# --- Environment and infrastructure ----------------------------------------

doctor: ## Check the WSL development environment
	@bash scripts/doctor.sh

up: ## Start PostgreSQL, MinIO and Mailpit in the background
	docker compose up -d

down: ## Stop the services (data is kept)
	docker compose down

ps: ## Show the state of the services
	docker compose ps

logs: ## Follow the logs of all services
	docker compose logs -f

storage-setup: ## Re-run the MinIO setup (bucket, policy, backend user)
	docker compose run --rm minio-setup

storage-check: ## Run the guided MinIO check
	uv run --env-file .env scripts/storage_check.py

reset-data: ## DANGER: stop services and delete all local data volumes
	docker compose down -v

db-shell: ## Open psql on the development database
	docker compose exec postgres sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

# --- Backend ----------------------------------------------------------------

install: ## Install/update Python dependencies (uv workspace)
	@# --inexact keeps the optional semantic packages (make install-semantic).
	uv sync --inexact

install-semantic: ## Optional: PyTorch (CPU) + Sentence Transformers for the embedding recommenders
	@# PyTorch from its CPU-only index: ~200 MB instead of several GB of CUDA libraries.
	uv pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9"
	uv pip install "sentence-transformers>=5.1"
	@echo "Restart the API, then prepare the model in Administration → Algorithmes."

api: ## Run the API with auto-reload on http://127.0.0.1:8000
	$(BACKEND) uv run uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000

migrate: ## Apply all database migrations
	$(BACKEND) uv run alembic upgrade head

migration: ## Draft a migration from the models: make migration m="add users"
	$(BACKEND) uv run alembic revision --autogenerate -m "$(m)"

admin: ## Create (or promote) the administrator from ADMIN_EMAIL in .env
	$(BACKEND) uv run python -m app.cli create-admin

seed: ## Load the French demonstration catalogue (idempotent)
	$(BACKEND) uv run python -m app.cli seed-demo

media-cleanup: ## Remove expired uploads and orphan files from MinIO
	$(BACKEND) uv run python -m app.cli cleanup-media

events-purge: ## Delete raw events older than EVENT_RETENTION_DAYS (default 365)
	$(BACKEND) uv run python -m app.cli purge-events

test: ## Run the backend test suite
	$(BACKEND) uv run pytest

lint: ## Static checks: ruff (lint + format) and mypy
	$(BACKEND) uv run ruff check . && uv run ruff format --check . && uv run mypy app tests

format: ## Auto-format and auto-fix the backend code
	$(BACKEND) uv run ruff format . && uv run ruff check --fix .

check: lint test ## Everything CI would run

# --- Frontend (React) ------------------------------------------------------------

web-install: ## Install the exact frontend dependencies from package-lock.json
	$(FRONTEND) npm ci

web: ## Run the React app on http://localhost:5173 (needs `make api` too)
	$(FRONTEND) npm run dev

web-build: ## Production build of the React app into frontend/dist
	$(FRONTEND) npm run build

web-test: ## Run the frontend tests
	$(FRONTEND) npm test

web-lint: ## Static checks: TypeScript, ESLint, Prettier
	$(FRONTEND) npm run typecheck && npm run lint && npm run format:check

web-format: ## Auto-format the frontend code
	$(FRONTEND) npm run format

check-all: check web-lint web-test ## Backend and frontend checks
