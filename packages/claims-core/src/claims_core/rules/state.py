"""The claim as the rules see it while they run: frozen, so every rule returns a new state."""

from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Self

from claims_core.adjudication import (
    ClaimInput,
    ClauseAnswer,
    Finding,
    FindingKind,
    LineResult,
    Step,
)
from claims_core.policy import DayCare

UNKNOWN_START = "not verified: the first policy start date is known only to the core system"


@dataclass(frozen=True)
class RoomPrice:
    """The room charged above its clause 4.1 limit: what 4.2 scales the other lines by."""

    limit: Decimal  # per day
    rate: Decimal  # per day, as charged


@dataclass(frozen=True)
class CoPaid:
    """The plan's own co-pay: the one for a hospital outside the network is added to its percentage
    and taken from the same amount."""

    amount: Decimal  # before any co-pay
    percent: Decimal


@dataclass(frozen=True)
class Working:
    claim: ClaimInput
    lines: tuple[LineResult, ...]
    total: Decimal | None = None  # set once the line payables are summed
    steps: tuple[Step, ...] = ()  # claim-level steps
    findings: tuple[Finding, ...] = ()
    day_care: DayCare | None = None  # the plan's rule, once this is known to be a day-care claim
    room: RoomPrice | None = None
    co_paid: CoPaid | None = None

    @classmethod
    def start(cls, claim: ClaimInput) -> Self:
        lines = tuple(
            LineResult(priced, priced.line.amount or Decimal(0)) for priced in claim.lines
        )
        return cls(claim, lines)

    def found(self, kind: FindingKind, rule_id: str, clause_id: str | None, text: str) -> Self:
        return replace(self, findings=(*self.findings, Finding(kind, rule_id, clause_id, text)))

    def line_step(self, index: int, rule_id: str, clause_id: str | None, note: str,
                  after: Decimal) -> Self:  # fmt: skip
        line = self.lines[index]
        step = Step(rule_id, clause_id, note, line.payable, after)
        updated = replace(line, payable=after, steps=(*line.steps, step))
        return replace(self, lines=(*self.lines[:index], updated, *self.lines[index + 1 :]))

    def claim_step(self, rule_id: str, clause_id: str | None, note: str, after: Decimal) -> Self:
        before = self.total if self.total is not None else Decimal(0)
        step = Step(rule_id, clause_id, note, before, after)
        return replace(self, total=after, steps=(*self.steps, step))


def unsettled(text: str, answer: ClauseAnswer | None) -> str:
    """An officer finding's text, with why the model's answer could not be used, if it was not."""
    return f"{text} ({answer.note})" if answer is not None and answer.note else text


def round_to(amount: Decimal, unit: Decimal) -> Decimal:
    """Half-up to the ruleset's unit (1 = whole rupees), the only rounding mode the policy uses."""
    return (amount / unit).quantize(Decimal(1), rounding=ROUND_HALF_UP) * unit
