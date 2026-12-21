# Changelog

Notable changes, newest first. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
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
- LLM settings: `LLM_MODEL_EXTRACTION`, `LLM_MODEL_REASONING` and `LLM_PROVIDER_REGION` are replaced
  by per-task routes (`LLM_ROUTE_*`) and per-provider regions (`LLM_REGION_*`); `OPENAI_API_KEY`
  and `GEMINI_API_KEY` join `ANTHROPIC_API_KEY`.
- Default routes now use Gemini (3.5 Flash-Lite, Helium, 4 Neon), each task with a fallback
  model; a Gemini key also needs `GEMINI_PAID_TIER=true`.
