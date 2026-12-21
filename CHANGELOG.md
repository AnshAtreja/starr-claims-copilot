# Changelog

Notable changes, newest first. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Discovery pack (M1): stakeholders, as-is process, open questions and blocker log; data findings
  with worked gold-set examples; 5-officer rollout plan with success metrics, risks and the data
  residency approach.
- `ARCHITECTURE.md` and ADRs 0001-0007.
- Python `uv` workspace (`claims-core`, `claims-infra`, `api`, `worker`, `core-mock`, `evals`),
  strict typing, linting, import-boundary tests and CI.
- Eval hook contract vocabulary (`claims_core.contract`) pinned by tests.
- `make data`: fetches or copies the claims pack and verifies it against a SHA-256 manifest.
