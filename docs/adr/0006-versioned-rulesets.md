# ADR-0006: Policy rules are versioned rulesets, pinned per adjudication

- Status: accepted
- Date: 2026-12-21

## Context
Three plans share clause numbers but differ in limits and co-pay. The client will change scope
mid-week (a new claim type and a new co-pay rule). Decisions already made must stay reproducible
after a rule changes, for audit and for disputes.

## Decision
Plan parameters (room-rent limits, item lists, sub-limits, co-pay conditions, decision
thresholds, clause ids) live in versioned YAML rulesets with an effective date. Rule logic stays
in code, one module per rule, reading its parameters from the ruleset. Each adjudication stores
the ruleset version it used. A change request ships as a new ruleset version plus any new rule
module, with evals before and after.

## Consequences
- Most changes are configuration plus tests; past adjudications re-run identically.
- The workbench can show which version decided a claim and what changed.
- Two places to look (YAML and rule module); the rule module documents which parameters it reads.

## Alternatives considered
- **Hard-coded constants:** every change is a code edit and history is lost.
- **A rules-engine product (for example Drools):** heavy for about ten rules, and harder to explain
  and test than plain functions.

## Notes (Phase 2, 22 Dec)
- Rulesets live at `rulesets/`, one YAML file per plan version (`smart-2026.1.yaml`), each
  parameter filed under its clause, plus the clause index copied from the policy wording. The
  pydantic models in `claims_core.policy` validate them when a process starts; a bad file stops
  the worker instead of mispricing claims.
- Hospital wording (bill-line patterns, ICU room words, condition terms with ICD-10 prefixes,
  exclusion and accident hints) is shared by every plan, so it lives in one versioned table
  (`wording-2026.1.yaml`); each adjudication stores both versions.
- The ruleset in force on the admission date is chosen (latest `effective_from` on or before it).
- Tests check each clause index against its wording PDF and each parameter against its clause's
  text ("1% of the sum insured", "INR 40,000 per eye", "10%", "aged 61 or above at admission").
- The seam is for any change, not a particular one. Nothing in the rulesets or the rules
  anticipates a requirement the client has not stated: no spare parameters, no empty rules. What
  makes a change cheap is what three plans and eleven rules already use.
