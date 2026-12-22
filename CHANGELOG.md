# Changelog

Notable changes, newest first. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Changed
- Gemini 3.5 Flash-Lite reads the pages by default, with Gemini Helium as its fallback
  (`LLM_ROUTE_EXTRACT_PAGE`). On the 60-claim pack both read every page alike, at ₹0.43 a claim
  against ₹2.70 (ADR-0008).
- Payables are rounded per line, half-up, as the gold set shows (data findings, section 7); the
  docs said "on the claim total" before.
- The files of a claim are rendered side by side: about 0.5 s a claim instead of 1.3 s
  on the development Mac.

### Fixed
- A claim with one of the brief's five fields on no document (for example no readable bill) is now
  a `query` with the reason. Before, a claim without a bill came out as `partial` with ₹0.

### Removed
- The perceptual hash of each page (migration `0003_drop_page_dhash.sql`). It was meant to spot
  copied bills, but unrelated hospital bills look more alike than some real copies (data findings,
  section 8).

### Added
- Fraud signals (Phase 3, M4): `duplicate_bill`, `impossible_dates`, `total_mismatch` and
  `name_age_mismatch`, one module each, with evidence that points to the page and field. A signal
  makes the decision a `query` under clause 7.4 and never changes the amount; it is raised only
  when a misread cannot explain it (ADR-0009). The eval hook's `fraud_flags` now come from them.
- Bill register: every bill is recorded in the order first presented, and the later claim with the
  same bill is flagged. `make seed` registers the claims pack's bills (free, safe to run again).
  Migration `0004_fraud.sql` adds `bill_register` and `fraud_signals`; signals are audited.
- Evals score the fraud flags (precision, recall, every miss and false alarm) against our labels in
  `evals/labels/fraud_flags.yaml`. A run now covers all 60 claims (`--claims gold` for the 20 the
  client labelled). On the pack: 7 of 7 flags with either model, 5 of 7 with OCR alone, no false
  alarm in any.
- Adjudication (Phase 2, M3): versioned plan rulesets in `rulesets/` (Smart, Family, Senior),
  each with its policy wording's clause index, and a shared wording table for hospital terms;
  `scripts/clause_index.py` builds the index from a wording PDF. A rules engine with one module
  per rule (waiting periods 3.1 and 3.2, exclusions 5.2, non-payables 5.1, room-rent limit 4.1
  and proportionate deduction 4.2, cataract sub-limit 4.3, co-pay 6.1, sum insured 1.3,
  rounding), each step recorded with rule id, clause, note and amounts before and after; decision
  logic with the insurer's reason wording. Model tasks `categorise_lines` and `interpret_clause`
  propose answers with a quoted clause, used only if the quote checks out; otherwise the line or
  question goes to an officer.
- Worker stages `member` and `adjudicate`: the eval hook's decision and payable now come from the
  rules. Migration `0002_adjudication.sql` stores each adjudication with its member snapshot,
  clause answers, lines and steps, keyed by an inputs hash and the ruleset versions, and audits it.
- Evals score the decision, exact payable, payable error, clauses and reason text. First report
  (`evals/reports/2026-12-22-claims.md`): 20/20 decisions and payables with the model readings
  (Gemini Helium or Flash-Lite), 15/20 decisions with OCR alone.
- `RULESETS_DIR` setting; `EXTRACT_WITH_MODEL=false` now turns off every model task.
- Ingestion and extraction (Phase 1, M2): PDF and photo rendering with EXIF rotation and deskew;
  Tesseract OCR with word boxes and slope-corrected rows; a keyword page classifier that asks a
  model only when unsure; a label-based OCR reader and a vision-model reader with per-type
  schemas, merged with fixed confidence levels and grounded to OCR boxes; deterministic checks
  (line items vs printed total, room rate x days, dates in order), with a second reading of a bill
  whose amounts fail them; fields resolved across documents with source priority, duplicate bill
  copies counted once and a reason for every choice.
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
