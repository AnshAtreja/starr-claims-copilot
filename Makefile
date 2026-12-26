# One core for each page that Tesseract reads, as in our image.
export OMP_THREAD_LIMIT ?= 1

.DEFAULT_GOAL := help
.PHONY: help install lint fmt typecheck test check data seed claims up down logs api worker web web-check \
	web-types user core-mock core-sync reconcile core-check submit images deploy live-secrets eval eval-live \
	eval-wording eval-change eval-chat eval-hindi eval-check llm-check llm-smoke

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-12s %s\n", $$1, $$2}'

install: ## Install the Python workspace, the dev tools and the web app
	uv sync --all-packages
	pnpm --dir apps/web install --frozen-lockfile

lint: ## Ruff lint and format check
	uv run ruff check .
	uv run ruff format --check .

fmt: ## Auto-format and apply safe lint fixes
	uv run ruff format .
	uv run ruff check --fix .
	pnpm --dir apps/web run format

typecheck: ## mypy (strict)
	uv run mypy

test: ## pytest
	uv run pytest

check: lint typecheck test eval-check web-check ## Everything CI runs, but for the containers

data: ## Put the claims pack in data/raw (FROM=<dir> copies a local copy instead of downloading)
	uv run python scripts/fetch_claims_pack.py $(if $(FROM),--from $(FROM),)

seed: ## Load the pack's bills (duplicate detection) and members (mock core); needs `make data`, `make up`; free
	uv run python scripts/seed_pack.py

claims: ## Put the pack's claims in the queue as if they had just arrived (CLAIMS="CLM001 CLM016", else all 60)
	uv run python scripts/load_claims.py $(CLAIMS)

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

web: ## Run the workbench on :5173 (needs `make api`; the README lists the test logins)
	pnpm --dir apps/web run dev

web-check: ## Lint, types, tests and production build of the workbench
	pnpm --dir apps/web run check
	pnpm --dir apps/web run build

web-types: ## Bring the workbench's API types up to date after a change of the API
	uv run python -m claims_api.openapi
	pnpm --dir apps/web run types

user: ## Workbench accounts (ARGS='add meera "Meera Rao" --role supervisor', 'password meera', 'block meera', 'list')
	uv run python -m claims_api.people $(ARGS)

core-mock: ## Run the mock of the insurer's SOAP core on :8090 (ARGS="--busy-rate 0.2 --latency 2 20")
	uv run python -m core_mock --policies data/work/core-policies.json $(ARGS)

core-sync: ## Deliver officers' decisions to the core system (run one)
	uv run python -m claims_worker.core_sync

reconcile: ## Compare the last days' decisions with the core, and send again what it does not have (DAYS=7)
	uv run python -m claims_worker.reconcile --days $(or $(DAYS),7)

core-check: ## Call the core that .env chooses and show its replies, masked (SUBMIT=1 also submits a test claim)
	uv run python scripts/core_check.py $(if $(SUBMIT),--submit,)

submit: ## Send one pack claim to the local eval hook and wait (CLAIM=CLM001)
	uv run python scripts/submit_claim.py $(CLAIM)

eval: ## Score the claims pack and write a report to evals/reports/ (free: replays what models answered here)
	uv run python -m claims_evals.run $(ARGS)

images: ## Build the two images that infra/compose.yaml runs (docs/deployment/on-prem.md)
	docker build --file infra/app.Dockerfile --tag starr-copilot-app:latest .
	docker build --file infra/web.Dockerfile --tag starr-copilot-web:latest .

deploy: ## Build this folder's version and switch the live link to it (docs/deployment/aws.md)
	uv run python infra/aws/live.py deploy

live-secrets: ## Copy the Gemini key and the core's login from .env to AWS; only names are shown
	uv run python infra/aws/live.py secrets

eval-live: ## Send the pack's claims to a running copy and score its answers (URL=https://... CLAIMS=gold)
	uv run python -m claims_evals.live $(or $(URL),http://localhost:8080) --claims $(or $(CLAIMS),pack)

eval-wording: ## Try the models on made-up wording that the claims pack never uses (replays: free)
	uv run python -m claims_evals.wording $(ARGS)

eval-change: ## Try the client's change request CR-001 on made-up claims, before and after (free)
	uv run python -m claims_evals.change_request $(ARGS)

eval-chat: ## Ask the chat questions with known answers about made-up claims (replays: free)
	uv run python -m claims_evals.chat $(ARGS)

eval-hindi: ## Try made-up claims whose papers are in Hindi (replays: free)
	uv run python -m claims_evals.hindi $(ARGS)

eval-check: ## Make the reports on made-up claims again and compare them with the repo's (free, no key)
	uv run python -m claims_evals.repeat

llm-check: ## Check LLM keys, routes, prices and model ids (free calls only)
	uv run python -m claims_infra.llm.check

llm-smoke: ## One tiny live request per routed model (well under one US cent)
	uv run python -m claims_infra.llm.check --live
