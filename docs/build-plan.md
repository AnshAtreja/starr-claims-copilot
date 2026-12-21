# Build plan (21-27 Dec 2026, IST)

Scoring drives the order: 48 of 100 points come from accuracy on hidden claims (extraction 18,
adjudication 20, fraud 10). So the end-to-end path through the eval hook works first, accuracy is
tuned with evals, and the workbench and polish come after. The change request lands on day 2 and
gets capacity the moment it unlocks.

| Day | Date | Focus | Deliverables | Done when |
|---|---|---|---|---|
| 0 | Mon 21 (evening) | Discovery and foundations | Data analysis, discovery, rollout plan, architecture, ADRs, agent rules, workspace skeleton, CI | `make check` green; docs committed |
| 1 | Tue 22 | **M2 ingestion and extraction** | Postgres schema and migrations; job queue (leases, backoff, dead letter); storage; intake (uploads and SSRF-safe URL download); page rendering; Tesseract OCR with boxes; page classifier; LLM gateway (residency guard, record/replay cache, cost); per-type extraction schemas; grounding; field resolution; eval hook wired end to end; field-level eval | `make eval` reports field F1 on the 20 gold claims; the eval hook returns `ready` for a local claim |
| 2 | Wed 23 | **M3 adjudication**, CR intake at 10:00 | CR restated with questions and impact analysis within the hour; clause index from the wordings; versioned plan rulesets; rules engine with line steps; decision logic; LLM categorisation with verified citations; mock core (SOAP) and member lookup; adjudication evals | Gold payable exact on ≥ 18/20 (target 20/20); decision accuracy ≥ 18/20 |
| 3 | Thu 24 | **M4 fraud, M6 core adapter, M7 change request** | Four detectors and the bill registry (pre-seeded with the 60-claim pack); SOAP adapter with sessions, retries, circuit breaker, idempotency, outbox and reconciliation, tested with fault injection; CR shipped as a new ruleset version with changelog and updated evals | Fraud precision and recall on the pack reported; adapter tests green under injected faults; CR evals green |
| 4 | Fri 25 | **M5 workbench, G2 audit** | Login and seeded users; queue; claim view with page viewer and highlight boxes; adjudication table with citations; flags panel; approve and override with reasons; audit timeline; turnaround and override metrics | An officer can process a claim end to end in the browser |
| 5 | Sat 26 | **Deploy and harden** | Mumbai VM, Compose, Caddy TLS, backups; eval hook enabled; all 60 claims through the live URL; failure drills (kill a worker, core down, slow core); bonus features as time allows (grounded officer chat, Hindi handwriting, on-prem guide) | Live link works in an incognito window; drills recover |
| 6 | Sun 27 | **Docs and submission** | Final eval report; README, ARCHITECTURE and AI usage log; demo script; repo made public; submit by 20:00 (4 hours of buffer) | Submitted |

## Cut list (if we fall behind, cut from the top)

1. Bonus features (grounded chat, Hindi handwriting).
2. Metrics charts (keep the numbers, drop the charts).
3. Perceptual-hash duplicate fallback (keep the bill-number fingerprint).
4. Reconciliation scheduling (keep the on-demand reconcile command).

Never cut: the eval hook, payable accuracy, the audit trail, the change request, the deployment.
