# Short aliases for everyday commands. Run `make help` to list them.
# Every target is a plain command that you can also type yourself.

.DEFAULT_GOAL := help
.PHONY: help doctor up down ps logs storage-check reset-data

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-15s %s\n", $$1, $$2}'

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

storage-check: ## Run the guided MinIO check
	uv run --env-file .env scripts/storage_check.py

reset-data: ## DANGER: stop services and delete all local data volumes
	docker compose down -v
