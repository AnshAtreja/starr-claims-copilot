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
