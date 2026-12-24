"""What adjudication reads and what it produces (ARCHITECTURE section 7).

Every amount carries the steps that made it: rule id, clause, a plain-words note, and the amount
before and after. Inputs are frozen, so the same inputs and ruleset always give the same output.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from claims_core.categories import LineCategory
from claims_core.checks import Problem
from claims_core.contract import ClaimType
from claims_core.member import Member
from claims_core.policy import Citation, Ruleset
from claims_core.signals import Signal
from claims_core.terms import TermTable


@dataclass(frozen=True)
class BillLine:
    page_id: str
    position: int  # order on its bill page
    description: str
    amount: Decimal | None  # None: unreadable


@dataclass(frozen=True)
class PricedLine:
    """A bill line placed in a policy category, with the clause words that cover it."""

    line: BillLine
    category: LineCategory | None  # None: unresolved, so an officer decides
    item: str | None = None  # the clause 5.1 item, for non-payable lines
    source: str = "wording table"  # or "model (verified)", "unresolved"
    citation: Citation | None = None
    note: str = ""


@dataclass(frozen=True)
class Stay:
    admission: date | None
    discharge: date | None
    room_type: str | None
    room_rate: Decimal | None  # per day, as billed
    room_days: int | None

    @property
    def rules_on(self) -> date | None:
        """The date that chooses the rules: the admission. When no document gives it, the discharge
        is the nearest date we have; such a claim goes to an officer in any case."""
        return self.admission or self.discharge


@dataclass(frozen=True)
class Treatment:
    diagnosis: str | None
    icd10: str | None
    procedure: str | None
    hospital: str | None

    def texts(self) -> tuple[str | None, ...]:
        return (self.diagnosis, self.procedure)


class Question(StrEnum):
    """Clause questions that need reading the treatment's wording against the policy."""

    LISTED_CONDITION = "listed_condition"  # clause 3.2: is it a condition with a waiting period?
    ACCIDENT = "accident"  # clause 3.1: was it an accident (exempt from the initial wait)?
    EXCLUSION = "exclusion"  # clause 5.2: is the treatment excluded?


@dataclass(frozen=True)
class ClauseAnswer:
    question: Question
    applies: bool | None  # None: not settled, so an officer decides
    item: str | None = None  # the listed condition or exclusion named
    source: str = "wording table"  # or "model (verified)", "model (not verified)", ...
    citation: Citation | None = None
    note: str = ""


@dataclass(frozen=True)
class ClaimInput:
    ruleset: Ruleset
    terms: TermTable
    member: Member
    stay: Stay
    treatment: Treatment
    lines: tuple[PricedLine, ...]
    answers: Mapping[Question, ClauseAnswer] = field(default_factory=dict)
    # Read only by rulesets that have a rule about them (CR-001):
    says_day_care: bool = False  # the discharge summary has the words
    network: bool | None = None  # whether the hospital is in the network; None: nobody has said
    # Read by the decision only: what is wrong with the documents never changes an amount.
    problems: tuple[Problem, ...] = ()
    signals: tuple[Signal, ...] = ()


@dataclass(frozen=True)
class Step:
    rule_id: str
    clause_id: str | None  # None for arithmetic such as rounding
    note: str  # plain words for the officer; amounts and clause words only, never PII
    before: Decimal
    after: Decimal


@dataclass(frozen=True)
class LineResult:
    line: PricedLine
    payable: Decimal
    steps: tuple[Step, ...] = ()

    @property
    def billed(self) -> Decimal:
        return self.line.line.amount if self.line.line.amount is not None else Decimal(0)


class FindingKind(StrEnum):
    CLAIM_TYPE = "claim_type"  # what kind of claim it is, and why
    REJECT = "reject"  # an eligibility rule fails: nothing is payable
    OFFICER = "officer"  # cannot be settled automatically: the claim goes to an officer
    NOTE = "note"  # recorded for the officer; changes nothing


@dataclass(frozen=True)
class Finding:
    kind: FindingKind
    rule_id: str
    clause_id: str | None
    text: str


@dataclass(frozen=True)
class Adjudication:
    ruleset_version: str
    terms_version: str
    lines: tuple[LineResult, ...]
    steps: tuple[Step, ...]  # claim-level, after the lines are summed
    billed: Decimal
    payable: Decimal  # after every rule; a reject still shows what would have been payable
    findings: tuple[Finding, ...]
    claim_type: ClaimType = ClaimType.INPATIENT

    def clauses_applied(self) -> tuple[str, ...]:
        """Clauses whose steps changed an amount, plus any clause that rejects the claim."""
        steps = [*(s for line in self.lines for s in line.steps), *self.steps]
        changed = {s.clause_id for s in steps if s.clause_id and s.before != s.after}
        rejecting = {f.clause_id for f in self.findings if f.kind is FindingKind.REJECT}
        return tuple(sorted(c for c in changed | rejecting if c is not None))
