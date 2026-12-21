# ADR-0001: The LLM reads, deterministic code decides

- Status: accepted
- Date: 2026-12-21

## Context
Claims need two different skills. Reading messy evidence (photos, handwriting, varied layouts,
free-text line items) is where language and vision models excel. Computing a payable amount is
arithmetic under written rules, and it must be exact, reproducible, testable and defensible to an
officer, an auditor and the regulator. A model that is right 98% of the time on money is wrong on
800 claims a month at Starr's volume.

## Decision
The LLM is limited to (a) reading documents into schema-validated fields and (b) mapping free text
to policy concepts (line category, whether a diagnosis is a waiting-period condition, accident or
illness), always returning a clause id and a verbatim quote that we verify. Everything else is
pure code in `claims_core`: date arithmetic, waiting periods, limits, proportionate deduction,
sub-limits, co-pay, rounding, fraud checks and the decision.

## Consequences
- Every rupee is reproducible from the facts and the ruleset version, and unit-testable.
- Model mistakes show up as wrong facts, which officers can see and correct at the source,
  instead of as wrong arithmetic hidden inside a model's answer.
- New rules need code or configuration changes, not prompt changes. That is slower for exotic
  rules but safer, and the change request shows it is fast enough.

## Alternatives considered
- **LLM computes the payable with a chain of thought:** not reproducible, hard to test, can drift
  between model versions; rejected.
- **No LLM at all (OCR + regex):** breaks on photos, handwriting and unseen wording; lower
  automation; kept as a degraded mode only.
