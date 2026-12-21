# Changelog

Notable changes, newest first. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Ingestion and extraction (Phase 1, M2): PDF and photo rendering with EXIF rotation and deskew;
  Tesseract OCR with word boxes and slope-corrected rows; a keyword page classifier that asks a
  model only when unsure; a label-based OCR reader and a vision-model reader with per-type
  schemas, merged with fixed confidence levels and grounded to OCR boxes; deterministic checks
  (line items vs printed total, room rate x days, dates in order) that send a failing bill for a
  re-read; fields resolved across documents with source priority, duplicate bill copies counted
  once and a reason for every choice.
- Postgres schema (`0001_phase1.sql`) and a migration runner; a job queue with leases,
  heartbeats, fencing tokens, backoff with jitter and a dead letter; content-addressed file
  storage; a hash-chained, append-only audit log with a chain verifier; the record/replay cache
  in Postgres.
- Worker (`python -m claims_worker`): runs claims a few at a time, checkpoints every stage so a
  retry resumes where it stopped, records progress, stage timings and model calls per claim.
- Eval hook (`POST /api/eval/claims`, `GET /api/eval/claims/{id}`), behind `EVAL_HOOK_ENABLED`:
  files as URLs (SSRF-safe download: public addresses only, every redirect checked, size and
  type limits) or inline base64; idempotent resubmission.
- Field-level evals (`make eval`): field F1 per configuration, ₹ per claim, latency per step and
  model calls, replayed from a cache so reruns cost nothing. First report: field F1 1.000 with
  Gemini Helium (₹2.58 per claim) or Flash-Lite (₹0.44), 0.960 with OCR alone. A paid
  run needs `--allow-spend` with a budget (`--max-spend-inr`); it stops before a claim that could
  push it past the budget.
- `make api`, `make worker`, `make submit CLAIM=...`; `EXTRACT_WITH_MODEL=false` runs OCR only.
- CI installs Tesseract and runs the database tests against a Postgres service.
- Provider-neutral LLM gateway core (ADR-0008): a `provider:model` route per task with fallbacks
  (`LLM_ROUTE_*`), a versioned price table, startup checks for providers, prices and residency,
  the record/replay cache, and a cost and latency record for every call; a scripted fake provider
  for tests; an architecture test that keeps provider SDKs inside the adapters.
- Gemini adapter (Google Gen AI SDK): page images inline, JSON constrained to the schema, effort
  mapped to thinking levels, usage normalised, HTTP and network failures mapped to retryable or
  final errors. Gateway hardening: a time limit per model, stop reasons (cut short, refused)
  billed and never used, a shared last-resort fallback (`LLM_FALLBACK_ROUTE`), and a reason on
  every failed call record without claim content. `make llm-check` (free) and `make llm-smoke`.
- Discovery pack (M1): stakeholders, as-is process, open questions and blocker log; data findings
  with worked gold-set examples; 5-officer rollout plan with success metrics, risks and the data
  residency approach.
- `ARCHITECTURE.md` and ADRs 0001-0008.
- Python `uv` workspace (`claims-core`, `claims-infra`, `api`, `worker`, `core-mock`, `evals`),
  strict typing, linting, import-boundary tests and CI.
- Eval hook contract vocabulary (`claims_core.contract`) pinned by tests.
- `make data`: fetches or copies the claims pack and verifies it against a SHA-256 manifest.

### Changed
- Postgres listens on host port 15432 (was 5433, which local installs often hold); update
  `DATABASE_URL` in an existing `.env`.
- LLM settings: `LLM_MODEL_EXTRACTION`, `LLM_MODEL_REASONING` and `LLM_PROVIDER_REGION` are replaced
  by per-task routes (`LLM_ROUTE_*`) and per-provider regions (`LLM_REGION_*`); `OPENAI_API_KEY`
  and `GEMINI_API_KEY` join `ANTHROPIC_API_KEY`.
- Default routes now use Gemini (3.5 Flash-Lite, Helium, 4 Neon), each task with a fallback
  model; a Gemini key also needs `GEMINI_PAID_TIER=true`.
