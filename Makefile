.DEFAULT_GOAL := help
.PHONY: help install lint fmt typecheck test check data up down logs eval

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-10s %s\n", $$1, $$2}'

install: ## Install all Python workspace packages and dev tools
	uv sync --all-packages

lint: ## Ruff lint and format check
	uv run ruff check .
	uv run ruff format --check .

fmt: ## Auto-format and apply safe lint fixes
	uv run ruff format .
	uv run ruff check --fix .

typecheck: ## mypy (strict)
	uv run mypy

test: ## pytest
	uv run pytest

check: lint typecheck test ## Everything CI runs

data: ## Put the claims pack in data/raw (FROM=<dir> copies a local copy instead of downloading)
	uv run python scripts/fetch_claims_pack.py $(if $(FROM),--from $(FROM),)

up: ## Start the local stack
	docker compose up -d --build

down: ## Stop the local stack
	docker compose down

logs: ## Follow stack logs
	docker compose logs -f --tail=100

eval: ## Run the evals and write a report to evals/reports/
	uv run python -m claims_evals.run
