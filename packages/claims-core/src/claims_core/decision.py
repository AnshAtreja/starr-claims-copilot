"""From an adjudication and the documents' problems to the claim's decision (ARCHITECTURE 7).

- reject: an eligibility rule fails (3.1, 3.2, 5.2), so nothing is payable, whatever the rules
  left open about the rest of the claim;
- query: inconsistent documents or a fraud signal (clause 7.4), or anything the rules could not
  settle; the payable is still computed, so the officer sees it;
- approve: the payable is at least the ruleset's share of the billed total (95%), else partial.

Reasons follow the insurer's gold set: why the claim is queried, if it is, then what set the
amount, e.g. "Bill total does not match its line items (clause 7.4); Payable as per policy" or
"Cataract sub-limit INR 30,000 (clause 4.3); Co-pay 20% (clause 6.1)". Between the two, claims under
the rules of 2027 say what type they are (CR-001). Reasons carry clause numbers and amounts, never
names or dates of birth.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from claims_core.adjudication import Adjudication, ClaimInput, FindingKind
from claims_core.checks import QUERY_TEXT, Problem
from claims_core.contract import ClaimType, Decision
from claims_core.rules import co_pay, non_network_co_pay, sub_limits
from claims_core.signals import CLAUSE, Signal

AS_PER_POLICY = "Payable as per policy"
# Steps stated as reasons: the first two as the gold set does, the third as CR-001 asks.
AMOUNT_RULES = (sub_limits.RULE_ID, co_pay.RULE_ID, non_network_co_pay.RULE_ID)


@dataclass(frozen=True)
class Outcome:
    decision: Decision
    payable: Decimal
    reasons: tuple[str, ...]
    clauses: tuple[str, ...]  # clauses that changed the amount or decided the claim
    claim_type: ClaimType = ClaimType.INPATIENT


def cited(text: str, clause: str | None) -> str:
    return f"{text} (clause {clause})" if clause else text


def decide(adjudication: Adjudication, claim: ClaimInput) -> Outcome:
    doubts = _about_documents(claim.problems, claim.signals)
    clauses, type_of_claim = adjudication.clauses_applied(), adjudication.claim_type
    what = _found(adjudication, FindingKind.CLAIM_TYPE)
    rejects = _found(adjudication, FindingKind.REJECT)
    if rejects:  # an open question cannot make it payable; documents that are wrong could
        decision = Decision.QUERY if doubts else Decision.REJECT
        reasons = (*doubts, *rejects, *what)
        return Outcome(decision, Decimal(0), reasons, clauses, type_of_claim)
    queries = (*doubts, *_found(adjudication, FindingKind.OFFICER))
    amounts = _unique(
        cited(step.note, step.clause_id)
        for step in adjudication.steps
        if step.rule_id in AMOUNT_RULES and step.before != step.after
    )
    payable = adjudication.payable
    # A queried claim still shows its basis.
    reasons = (*queries, *what, *(amounts or (AS_PER_POLICY,)))
    if queries:
        return Outcome(Decision.QUERY, payable, reasons, clauses, type_of_claim)
    share = claim.ruleset.decision.approve_min_percent
    decision = approve_or_partial(payable, adjudication.billed, share)
    return Outcome(decision, payable, reasons, clauses, type_of_claim)


def approve_or_partial(payable: Decimal, billed: Decimal, min_percent: Decimal) -> Decision:
    """What paying this much of the bill is called: small deductions still count as approved."""
    enough = payable > 0 and payable >= billed * min_percent / 100
    return Decision.APPROVE if enough else Decision.PARTIAL


def undecided(reason: str, problems: Sequence[Problem], signals: Sequence[Signal]) -> Outcome:
    """No ruleset could be chosen (the plan is unknown): an officer decides; nothing computed."""
    reasons = (reason, *_about_documents(problems, signals))
    return Outcome(Decision.QUERY, Decimal(0), reasons, ())


def _found(adjudication: Adjudication, kind: FindingKind) -> tuple[str, ...]:
    return _unique(cited(f.text, f.clause_id) for f in adjudication.findings if f.kind is kind)


def _about_documents(problems: Sequence[Problem], signals: Sequence[Signal]) -> tuple[str, ...]:
    """Why the documents need an officer. A signal that confirms a problem says the same words, so
    the officer reads it once."""
    texts = [QUERY_TEXT[problem.code] for problem in problems]
    return _unique(cited(*t) for t in (*texts, *((signal.reason, CLAUSE) for signal in signals)))


def _unique(texts: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(texts))
