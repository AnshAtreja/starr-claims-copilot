"""A plan's rules as data: the versioned ruleset (ADR-0006) with its clause index.

claims_infra loads the YAML files in `rulesets/` into these models; the rules in
`claims_core/rules` read them. Every parameter sits under the clause that states it, so each step
of an adjudication can cite its clause, and a test checks every clause text states its numbers.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, model_validator

from claims_core.categories import LineCategory
from claims_core.hindi.words import WordList
from claims_core.normalise import similarity
from claims_core.terms import Terms, TermTable


def _no_float(value: object) -> object:
    if isinstance(value, float):
        raise ValueError("write amounts and percentages as whole numbers or strings, not floats")
    return value


type Number = Annotated[Decimal, BeforeValidator(_no_float)]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PolicyDocument(_Frozen):
    title: str
    uin: str
    file: str
    sha256: str


class WaitingDays(_Frozen):
    clause: str
    days: int


class WaitingMonths(_Frozen):
    clause: str
    months: int
    conditions: tuple[str, ...]


class ItemList(_Frozen):
    clause: str
    items: tuple[str, ...]


class RoomLimit(_Frozen):
    """A daily room-rent limit: a fixed amount, or a percentage of the sum insured."""

    per_day: Number | None = None
    percent_of_sum_insured: Number | None = None

    @model_validator(mode="after")
    def _one_basis(self) -> Self:
        if (self.per_day is None) == (self.percent_of_sum_insured is None):
            raise ValueError("give exactly one of per_day and percent_of_sum_insured")
        return self

    def daily(self, sum_insured: Decimal | None) -> Decimal | None:
        """The limit in rupees per day; None when it depends on an unknown sum insured."""
        if self.per_day is not None:
            return self.per_day
        if sum_insured is None or self.percent_of_sum_insured is None:
            return None
        return sum_insured * self.percent_of_sum_insured / 100

    def basis(self, sum_insured: Decimal | None) -> str:
        if self.percent_of_sum_insured is None:
            return "a fixed limit"
        whole = percent_text(self.percent_of_sum_insured)
        return f"{whole} of the sum insured {inr(sum_insured)}" if sum_insured else whole


class RoomRent(_Frozen):
    clause: str
    phrase: str  # the clause's words for the bill line it limits
    normal: RoomLimit
    icu: RoomLimit


class Proportionate(_Frozen):
    clause: str
    scaled: Mapping[LineCategory, str]  # category -> the clause's words for it
    not_scaled: Mapping[LineCategory, str]


class SubLimit(_Frozen):
    clause: str
    condition: str  # a condition in the term table, e.g. "cataract"
    amount: Number
    per: Literal["eye", "claim"]


class CoPay(_Frozen):
    clause: str
    percent: Number
    from_age: int | None = None  # None: every claim


class DayCare(_Frozen):
    """The treatments a day-care claim is meant for. What makes a claim one: rules/claim_type.py."""

    clause: str
    treatments: Mapping[str, Terms]  # the clause's words for one -> how papers name it


class NonNetworkCoPay(_Frozen):
    clause: str
    percent: Number
    max_percent_in_total: Number  # together with the plan's own co-pay


class ClauseRef(_Frozen):
    clause: str


class Rounding(_Frozen):
    unit: Number  # 1 = whole rupees; always half-up
    per: Literal["line", "claim"]


class Thresholds(_Frozen):
    approve_min_percent: Number


class Ruleset(_Frozen):
    version: str
    plan: str
    plan_names: tuple[str, ...]
    effective_from: date
    wording: PolicyDocument
    initial_waiting_period: WaitingDays
    specific_waiting_period: WaitingMonths
    exclusions: ItemList
    non_payable: ItemList
    room_rent: RoomRent
    proportionate_deduction: Proportionate
    sub_limits: tuple[SubLimit, ...] = ()
    co_pay: CoPay
    # Since 2027 (CR-001). Under a version without them every claim is an inpatient claim, and it
    # makes no difference whether the hospital is in the network.
    day_care: DayCare | None = None
    non_network_co_pay: NonNetworkCoPay | None = None
    sum_insured: ClauseRef
    rounding: Rounding
    decision: Thresholds
    clauses: Mapping[str, str]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        cited = [
            self.initial_waiting_period.clause, self.specific_waiting_period.clause,
            self.exclusions.clause, self.non_payable.clause, self.room_rent.clause,
            self.proportionate_deduction.clause, self.co_pay.clause, self.sum_insured.clause,
            *(limit.clause for limit in self.sub_limits),
            *(rule.clause for rule in (self.day_care, self.non_network_co_pay) if rule),
        ]  # fmt: skip
        missing = sorted({c for c in cited if c not in self.clauses})
        if missing:
            raise ValueError(f"parameters cite clauses the index lacks: {missing}")
        scaled, flat = self.proportionate_deduction.scaled, self.proportionate_deduction.not_scaled
        priced = {LineCategory.ROOM_RENT, LineCategory.NON_PAYABLE, *scaled, *flat}
        if set(scaled) & set(flat) or priced != set(LineCategory):
            raise ValueError("every line category must be scaled or not scaled, exactly once")
        return self

    def citation(self, category: LineCategory, item: str | None = None) -> "Citation":
        """The clause and the words in it that cover a bill line of this category."""
        if category is LineCategory.NON_PAYABLE:
            return Citation(self.non_payable.clause, item or "")
        if category is LineCategory.ROOM_RENT:
            return Citation(self.room_rent.clause, self.room_rent.phrase)
        rule = self.proportionate_deduction
        phrase = rule.scaled.get(category) or rule.not_scaled[category]
        return Citation(rule.clause, phrase)


@dataclass(frozen=True)
class Citation:
    """A clause id and words quoted from it. Quotes are checked against the clause index."""

    clause_id: str
    quote: str


@dataclass(frozen=True)
class RuleBook:
    """Every ruleset version for every plan, the shared table of hospital wording, and the list of
    words in Hindi that bring a page to that wording."""

    rulesets: tuple[Ruleset, ...]
    terms: TermTable
    hindi: WordList

    def plan_for(self, text: str | None) -> str | None:
        """The plan a printed plan name refers to, allowing for OCR noise; None if unclear."""
        if not text:
            return None
        scores: dict[str, float] = {}
        for ruleset in self.rulesets:
            for name in ruleset.plan_names:
                score = similarity(" ".join(text.split()), name)
                scores[ruleset.plan] = max(scores.get(ruleset.plan, 0.0), score)
        ranked = sorted(scores.items(), key=lambda item: -item[1])
        if not ranked or ranked[0][1] < 0.85:
            return None
        if len(ranked) > 1 and ranked[1][1] >= ranked[0][1] - 0.05:
            return None  # two plans fit about equally well: an officer decides
        return ranked[0][0]

    def ruleset(self, plan: str, on: date | None) -> Ruleset | None:
        """The version in force on a date (the admission date); the latest when it is unknown."""
        versions = sorted(
            (r for r in self.rulesets if r.plan == plan), key=lambda r: r.effective_from
        )
        if on is not None:
            versions = [r for r in versions if r.effective_from <= on]
        return versions[-1] if versions else None

    def version(self, version: str) -> Ruleset | None:
        """The ruleset an earlier adjudication was priced under."""
        return next((r for r in self.rulesets if r.version == version), None)


def percent_text(percent: Decimal) -> str:
    return f"{percent.normalize():f}%"


def days_text(days: int) -> str:
    return "1 day" if days == 1 else f"{days} days"


def inr(amount: Decimal | None) -> str:
    """Indian digit grouping, as the policy wordings print amounts: 'INR 1,00,000'."""
    if amount is None:
        return "INR ?"
    whole, _, paise = f"{abs(amount.quantize(Decimal('0.01'))):f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    grouped = ",".join([g for g in (head, *groups) if g] + [tail]) if head or groups else tail
    sign = "-" if amount < 0 else ""
    return f"INR {sign}{grouped}" + ("" if paise == "00" else f".{paise}")
