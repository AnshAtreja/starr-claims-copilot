# ADR-0003: One repo, a pure domain core, thin services

- Status: accepted
- Date: 2026-12-21

## Context
Five days, one engineer, a mid-week change request and an interview where every line must be
explained. The money logic must be testable in isolation, and the same code must run in the API,
the workers and the evals.

## Decision
A single repository: a `uv` workspace for Python plus a React + Vite app.
`packages/claims-core` holds pure domain logic with ports (`typing.Protocol`);
`packages/claims-infra` holds adapters (database, queue, storage, OCR, LLM, SOAP);
`services/api`, `services/worker` and `services/core-mock` are thin entry points; `evals/` reuses
the same packages. Import boundaries are enforced by tests in `tests/architecture/`.

## Consequences
- The rules engine and fraud detectors are tested with plain values, with no mocks or I/O.
- A change request touches one obvious place (rulesets and rules), and evals run the exact code
  that production runs.
- More packages to wire up than a single app; boundary tests keep them from eroding.

## Alternatives considered
- **A single FastAPI app with everything inside:** fastest to start, but money logic ends up mixed
  with HTTP and database code.
- **Microservices per stage:** network hops and deploy complexity without a scaling need.
- **Next.js for the UI:** a Node server to run for an internal tool behind a login; React + Vite
  ships static files that Caddy serves.
