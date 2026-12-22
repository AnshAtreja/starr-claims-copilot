.DEFAULT_GOAL := help
.PHONY: help install lint fmt typecheck test check data seed up down logs api worker submit eval llm-check llm-smoke

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-11s %s\n", $$1, $$2}'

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

seed: ## Register the claims pack's bills for duplicate detection (needs `make data` and `make up`; free)
	uv run python scripts/seed_bills.py

up: ## Start the local stack
	docker compose up -d --build

down: ## Stop the local stack
	docker compose down

logs: ## Follow stack logs
	docker compose logs -f --tail=100

api: ## Run the API on :8080 (needs `make up` for Postgres)
	uv run uvicorn claims_api.main:app --host 127.0.0.1 --port 8080

worker: ## Run a claim worker (EXTRACT_WITH_MODEL=false for free OCR-only runs)
	uv run python -m claims_worker

submit: ## Send one pack claim to the local eval hook and wait (CLAIM=CLM001)
	uv run python scripts/submit_claim.py $(CLAIM)

eval: ## Run the evals and write a report to evals/reports/ (replays recorded model answers: free)
	uv run python -m claims_evals.run $(ARGS)

llm-check: ## Check LLM keys, routes, prices and model ids (free calls only)
	uv run python -m claims_infra.llm.check

llm-smoke: ## One tiny live request per routed model (well under one US cent)
	uv run python -m claims_infra.llm.check --live
