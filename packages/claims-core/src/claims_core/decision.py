"""From an adjudication and the documents' problems to the claim's decision (ARCHITECTURE 7).

- reject: an eligibility rule fails (3.1, 3.2, 5.2), so nothing is payable;
- query: inconsistent documents (clause 7.4) or anything the rules could not settle; the
  payable is still computed, so the officer sees it;
- approve: the payable is at least the ruleset's share of the billed total (95%), else partial.

Reasons follow the insurer's gold set: why the claim is queried, if it is, then what set the
amount, e.g. "Bill total does not match its line items (clause 7.4); Payable as per policy" or
"Cataract sub-limit INR 30,000 (clause 4.3); Co-pay 20% (clause 6.1)". Reasons carry clause
numbers and amounts, never names or dates of birth.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from claims_core.adjudication import Adjudication, FindingKind
from claims_core.checks import Problem, ProblemCode
from claims_core.contract import Decision
from claims_core.policy import Ruleset
from claims_core.rules import co_pay, sub_limits

AS_PER_POLICY = "Payable as per policy"

# Document problems that send a claim to an officer, with the clause that covers them.
QUERY_PROBLEMS: dict[ProblemCode, tuple[str, str | None]] = {
    ProblemCode.LINES_DIFFER_FROM_TOTAL: ("Bill total does not match its line items", "7.4"),
    ProblemCode.DISCHARGE_BEFORE_ADMISSION: (
        "Discharge date before admission date on documents", "7.4",
    ),
    ProblemCode.ROOM_LINE_DIFFERS: ("Room rent line is not the daily rate times the days", "7.4"),
    ProblemCode.DUPLICATE_BILL_DIFFERS: ("Two copies of the bill do not match", "7.4"),
    ProblemCode.UNREADABLE_AMOUNT: ("A bill amount could not be read", None),
    ProblemCode.MISSING_FIELD: ("A required field is missing from the documents", None),
}  # fmt: skip
AMOUNT_RULES = (sub_limits.RULE_ID, co_pay.RULE_ID)  # steps the gold set states as reasons


@dataclass(frozen=True)
class Outcome:
    decision: Decision
    payable: Decimal
    reasons: tuple[str, ...]
    clauses: tuple[str, ...]  # clauses that changed the amount or decided the claim


def cited(text: str, clause: str | None) -> str:
    return f"{text} (clause {clause})" if clause else text


def decide(adjudication: Adjudication, problems: Sequence[Problem], ruleset: Ruleset) -> Outcome:
    queries = _unique(cited(*QUERY_PROBLEMS[p.code]) for p in problems if p.code in QUERY_PROBLEMS)
    officer = [f for f in adjudication.findings if f.kind is FindingKind.OFFICER]
    queries += _unique(cited(f.text, f.clause_id) for f in officer)
    rejected = [f for f in adjudication.findings if f.kind is FindingKind.REJECT]
    rejects = _unique(cited(f.text, f.clause_id) for f in rejected)
    amounts = _unique(
        cited(step.note, step.clause_id)
        for step in adjudication.steps
        if step.rule_id in AMOUNT_RULES and step.before != step.after
    )
    clauses = adjudication.clauses_applied()
    if rejects:
        decision = Decision.QUERY if queries else Decision.REJECT
        return Outcome(decision, Decimal(0), (*queries, *rejects), clauses)
    payable = adjudication.payable
    reasons = (*queries, *(amounts or (AS_PER_POLICY,)))  # a queried claim still shows its basis
    if queries:
        return Outcome(Decision.QUERY, payable, reasons, clauses)
    threshold = adjudication.billed * ruleset.decision.approve_min_percent / 100
    decision = Decision.APPROVE if payable >= threshold and payable > 0 else Decision.PARTIAL
    return Outcome(decision, payable, reasons, clauses)


def undecided(reason: str) -> Outcome:
    """No ruleset could be chosen (the plan is unknown): an officer decides; nothing computed."""
    return Outcome(Decision.QUERY, Decimal(0), (reason,), ())


def _unique(texts: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(texts))
