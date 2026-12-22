# Starr Health Claims Copilot

A claims copilot for a health insurer. It reads messy claim documents (scans, phone photos,
handwriting), extracts the facts with links back to the source page, adjudicates against the
policy wording with a deterministic rules engine and cited clauses, flags fraud, and gives claims
officers a workbench to approve or override. Decisions go to the insurer's legacy SOAP core
through an idempotent, retrying adapter, and everything is audited and measured by reproducible
evals. Designed to run in India: an AWS Mumbai VM, or on-prem with the same Docker Compose stack.

> Status: in active development (21-27 Dec 2026). The table below shows what is live.

## Feature status

| Area | Requirement | Status |
|---|---|---|
| M1 | Discovery, architecture, rollout plan, data residency | Drafted: [`docs/discovery/`](docs/discovery/), [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| M2 | Ingestion: multi-file upload, page classification, structured extraction, async with retries and progress | Phase 1, built 22 Dec: multi-file claims through the eval hook (workbench upload in Phase 5), page rendering with deskew, OCR with word boxes, rule-first page classifier, vision model + OCR readings with deterministic checks and re-reads, fields resolved across documents; Postgres job queue with retries, dead letter, resume from the last stage and progress. Field F1 on the 20 gold claims: 1.000 with the vision model (Gemini Flash-Lite by default, ₹0.43 per claim; Helium reads the same at ₹2.70), 0.960 with OCR alone (free) |
| M3 | Adjudication: deterministic rules + LLM clause interpretation with citations, reason on every line | Phase 2, built 22 Dec: versioned plan rulesets with the clause index of each policy wording; eleven rules, one module each (waiting periods, exclusions, line categories, non-payables, room-rent limit and proportionate deduction, sub-limits, co-pay, sum insured, rounding), each step with its rule id, clause and amounts before and after; the wording table places bill lines, and a model task places unfamiliar wording and answers clause questions, used only when its quote checks out against the clause. On the 20 gold claims: 20/20 decisions and 20/20 payables exact with the model readings |
| M4 | Fraud and quality signals | Phase 3, built 22 Dec: four detectors, one module each (`duplicate_bill`, `impossible_dates`, `total_mismatch`, `name_age_mismatch`), each with the values that disagree and the pages they are printed on. A signal sends the claim to an officer under clause 7.4 and never changes the amount. It is raised only when a misread cannot explain it: the vision model and OCR both read every page ([ADR-0009](docs/adr/0009-fraud-signals-a-misread-cannot-explain.md)). A bill register finds the same bill in another claim. Against our own labels (the client gave none), on all 60 claims: 7 of 7 flags with the model readings (Gemini Helium or Flash-Lite), 5 of 7 with OCR alone, no false alarm in any |
| M5 | Officer workbench: queue, source-linked fields, approve/override, turnaround metrics | Phase 5 |
| M6 | SOAP core adapter: sessions, retries, idempotency, reconciliation | Phase 4; sandbox contract published: [`docs/integration/core-soap-contract.md`](docs/integration/core-soap-contract.md) |
| M7 | Change request: new claim type and co-pay rule | Phase 6; unlocks Wed 23 Dec, 10:00 IST |
| G1 | Reproducible evals: field F1, payable error, decision accuracy, rupee cost, latency per step | `make eval` reports field F1, ₹ per claim and latency per step (Phase 1), decision accuracy, exact payables, payable error, clauses and reasons (Phase 2), and precision and recall of the fraud flags (Phase 3) |
| G2 | Audit trail of every automated and human decision | Append-only, hash-chained `audit_events` with a chain verifier (Phase 1); timeline in Phase 5 |
| Bonus | Hindi handwriting, grounded officer chat, Docker Compose on-prem install | Phase 8 |

## How it works

```
upload / eval hook → render pages → OCR (in-region) → classify → vision extraction (grounded to OCR boxes)
→ resolve fields across documents → member lookup (SOAP core) → fraud detectors
→ rules engine (cited clauses) → draft decision → officer approves or overrides → outbox → SOAP core
```

The model reads; deterministic code decides every rupee. See [`ARCHITECTURE.md`](ARCHITECTURE.md)
for the design, data model and trade-offs, and [`docs/adr/`](docs/adr/) for the decisions behind
it.

## Quickstart (local)

Prerequisites: Python 3.12 with [uv](https://docs.astral.sh/uv/), Docker, Tesseract
(`brew install tesseract`); Node 20 with pnpm once the web app lands.

```bash
cp .env.example .env          # then fill in secrets (never commit .env)
make install                  # Python workspace + dev tools
make llm-check                # LLM keys, routes and model ids (free); needs GEMINI_API_KEY
make data FROM=~/Downloads/starr_claims_v1   # or plain `make data` to download the pack
make up                       # local stack: Postgres on localhost:15432
make check                    # lint, format check, strict types, tests (database tests need `make up`)
```

Process a claim end to end on your machine (free: OCR only, no model calls):

```bash
EVAL_HOOK_ENABLED=true make api                    # terminal 1: API on :8080
EVAL_HOOK_ENABLED=true EXTRACT_WITH_MODEL=false make worker   # terminal 2
make submit CLAIM=CLM001                           # terminal 3: sends the pack's CLM001, waits for ready
```

To see a duplicate bill caught, register the pack's bills once (`make seed`, under a minute,
free), then `make submit CLAIM=CLM032`: a query, because its bill came with CLM004 first.

## Eval hook (automated tests)

Enabled with `EVAL_HOOK_ENABLED=true`. The contract is kept exactly as specified:

- `POST /api/eval/claims` with `{"claim_id", "policy_number", "files": ["<url>", ...], "network": true}`
  → `{"status_url"}`
- `GET <status_url>` → `{"status": "queued|processing|ready|failed", "result": {"decision":
  "approve|partial|reject|query", "payable_amount", "fields": {"patient_name", "admission_date",
  "discharge_date", "diagnosis", "total_billed"}, "fraud_flags": [...]}}`

Each item of `files` may be a URL (http or https; downloaded only from public addresses), a
`data:` URI or bare base64 string, or an object with `url` or base64 `content` and an optional
`name`. Sending the same request twice returns the same status URL. `result` is `null` until the
claim is `ready`. The decision and payable come from the rules engine; a claim whose plan cannot
be read is `query` with nothing payable, for an officer.

## Test logins

Demo users are seeded when the workbench lands (25 Dec) and will be listed here.

## Repository layout

```
apps/web/               officer workbench (React + Vite + TypeScript)
packages/claims-core/   pure domain: rules engine, fraud detectors, field resolution
packages/claims-infra/  adapters: Postgres, queue, storage, OCR, LLM gateway, SOAP client
services/api/           FastAPI: workbench API and eval hook
services/worker/        claim pipeline and core-sync workers
services/core-mock/     mock of the legacy SOAP core (sessions, latency, faults)
evals/                  eval runner, fraud labels and committed reports
docs/                   discovery, rollout plan, build plan, ADRs, integration, deployment
```

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md): system design, data model, trade-offs
- [`docs/discovery/discovery.md`](docs/discovery/discovery.md): stakeholders, process, open questions, blockers
- [`docs/discovery/data-findings.md`](docs/discovery/data-findings.md): what the claims pack taught us, with worked examples
- [`docs/discovery/rollout-plan.md`](docs/discovery/rollout-plan.md): 5-officer pilot, success metrics, risks, data residency
- [`docs/build-plan.md`](docs/build-plan.md): phased build plan and cut list
- [`docs/integration/core-soap-contract.md`](docs/integration/core-soap-contract.md): the core system's SOAP contract and how we use it
- [`docs/deployment/aws.md`](docs/deployment/aws.md): AWS free-plan deployment, sizing and credit forecast
- [`docs/adr/`](docs/adr/): architecture decision records
- [`AGENTS.md`](AGENTS.md): engineering rules for contributors and coding agents

## AI usage log

I use an AI coding assistant (Claude Code) as a pair programmer. It explores data, drafts code and
documents under my direction; I review the changes and keep the decisions in `docs/adr/`.

| Date | What the assistant did | Owner decisions and checks |
|---|---|---|
| 21-22 Dec | Surveyed the claims pack (page renders, OCR sample, hash checks), diagnosed the unreachable SOAP host, recomputed gold-set amounts from the documents, drafted the discovery, architecture and ADR documents, scaffolded the workspace, CI and agent rules | Chose the stack (Python + React/Vite), the Claude API for the pilot, a Mumbai VM for hosting, and a private repo until submission |
| 22 Dec | Read the relocated SOAP sandbox's published contract (without credentials) and updated the integration design; researched the AWS free-plan limits and sized the deployment; created a local AWS CLI profile; reworked the build plan into phases | Asked for a phased plan; supplied the new sandbox URL; opened the AWS account on the free plan; does every sign-in personally |
| 22 Dec | Phase 1: surveyed OCR on all 286 pack files, then built page rendering with deskew, OCR row grouping, the page classifier, the OCR and vision-model readers, checks and re-reads, resolution across documents, the eval runner, the Postgres schema, job queue, audit chain, SSRF-safe downloader, worker and eval hook, with unit, database and end-to-end tests | Asked for Phase 1; ran nothing billed without approval (every eval so far is OCR-only and free) |
| 22 Dec | Added a spending cap to the eval runner, piloted the paid eval on 2 claims (₹5.04), then compared OCR only, Gemini Helium and Gemini Flash-Lite on the 20 gold claims (₹53.14) | Approved the paid run with a budget of about $1-2 (at most ₹170); ₹58 spent in all |
| 22 Dec | Phase 2: transcribed the three policy wordings into versioned rulesets with a script and tests that check them against the PDFs, found from the gold set that payables are rounded per line, then built the rules engine, decision logic, citation checks, the categorisation and clause-question model tasks, the member and adjudicate stages, migration 0002 and decision scoring in the evals | Asked for Phase 2; the evals ran on recorded model answers only (free) |
| 22 Dec | Phase 3: labelled fraud in all 60 claims from the page images before writing any detector, then built the four detectors, the bill register, the signals table, the fraud stage and its scoring; found and fixed a Phase 1 gap (a claim with no readable bill came out as partial with ₹0 instead of a query); measured the planned image hash and removed it because it misled; ran both models on claims 21 to 60 and compared them on all 60 | Asked for Phase 3, and for modular code that does not guess the coming change request; approved the paid run (₹124 spent of ₹170 allowed); made Flash-Lite the default reader on its results |
| 22 Dec | Compared OpenAI, Gemini and Claude prices and India-residency options from the providers' own documentation; designed per-task model routes; built the provider-neutral LLM gateway core with tests; then compared Gemini models per task, built the Gemini adapter, timeouts and fallbacks, and checked Bedrock's India profiles with read-only AWS calls | Raised the cost question and asked for switchable providers; chose Gemini as the first provider; created and funded the key, kept it out of chat, and approved the live smoke test (3 calls, $0.0032) |
