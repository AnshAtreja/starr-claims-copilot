"""What the rules took off a bill, rule by rule: the answer to "why is this less than billed?"."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from claims_core.adjudication import Step
from claims_core.engine import LINE_TOTAL
from claims_core.rules import rounding


@dataclass(frozen=True)
class Deduction:
    rule_id: str
    clause_id: str | None
    amount: Decimal


def deductions(lines: Iterable[Sequence[Step]], claim: Sequence[Step]) -> tuple[Deduction, ...]:
    """The largest first. They add up to exactly what separates the amount payable from the amount
    billed: a rounding counts with the rule whose fraction it settles, and the total of the lines
    is a sum, not a deduction."""
    taken: dict[tuple[str, str | None], Decimal] = {}
    for steps in (*lines, claim):
        rule: tuple[str, str | None] | None = None
        for step in steps:
            if step.rule_id == LINE_TOTAL:
                continue
            if rule is None or step.rule_id != rounding.RULE_ID:
                rule = (step.rule_id, step.clause_id)
            taken[rule] = taken.get(rule, Decimal(0)) + step.before - step.after
    found = (Deduction(rule, clause, amount) for (rule, clause), amount in taken.items() if amount)
    return tuple(sorted(found, key=lambda d: (-d.amount, d.rule_id)))
