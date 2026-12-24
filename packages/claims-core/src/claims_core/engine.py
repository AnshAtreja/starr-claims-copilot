"""Runs the rules in order over one claim (ARCHITECTURE section 7). Pure and deterministic:
the same input and ruleset always give the same adjudication, step for step."""

from dataclasses import replace
from decimal import Decimal

from claims_core.adjudication import Adjudication, ClaimInput, Step
from claims_core.contract import ClaimType
from claims_core.rules import CLAIM_RULES, ELIGIBILITY, LINE_RULES
from claims_core.rules.state import Working

LINE_TOTAL = "LINE_TOTAL"


def adjudicate(claim: ClaimInput) -> Adjudication:
    state = Working.start(claim)
    for rule in (*ELIGIBILITY, *LINE_RULES):
        state = rule(state)
    billed = sum((line.billed for line in state.lines), Decimal(0))
    payable = sum((line.payable for line in state.lines), Decimal(0))
    total = Step(LINE_TOTAL, None, "sum of the line payables", billed, payable)
    state = replace(state, total=payable, steps=(total,))
    for rule in CLAIM_RULES:
        state = rule(state)
    return Adjudication(
        ruleset_version=claim.ruleset.version,
        terms_version=claim.terms.version,
        lines=state.lines,
        steps=state.steps,
        billed=billed,
        payable=state.total if state.total is not None else payable,
        findings=state.findings,
        claim_type=ClaimType.DAYCARE if state.day_care else ClaimType.INPATIENT,
    )
