"""Who is insured, on what plan, for how much: the member snapshot adjudication reads.

The core system (`GetPolicy`) is the system of record. When it is not connected or does not
answer, the claim's ID card gives the plan, sum insured and date of birth. The first policy start
date exists only in the core, so without it waiting periods are recorded as not verified.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class PolicyRecord:
    """What the core's GetPolicy returns (docs/integration/core-soap-contract.md)."""

    policy_number: str
    plan: str
    member_name: str
    age: int | None
    gender: str | None
    date_of_birth: date | None
    sum_insured: Decimal | None
    first_policy_start: date | None


@dataclass(frozen=True)
class Member:
    plan: str | None  # a ruleset plan key such as "smart"; None if it could not be told
    sum_insured: Decimal | None
    age_at_admission: int | None
    first_policy_start: date | None  # only the core knows it
    sources: Mapping[str, str] = field(default_factory=dict)  # field -> where it came from
    notes: tuple[str, ...] = ()


def age_on(born: date, on: date) -> int:
    """Completed years on a date: 61 from the day of the 61st birthday."""
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def resolve_member(
    documents: Mapping[str, str | None],
    record: PolicyRecord | None,
    *,
    plan_for: Callable[[str | None], str | None],
    admission: date | None,
) -> Member:
    """`documents` holds the claim's resolved values: plan, sum_insured, date_of_birth, age."""
    sources: dict[str, str] = {}
    notes: list[str] = []
    plan = _plan(documents, record, plan_for, sources, notes)
    sum_insured = record.sum_insured if record and record.sum_insured is not None else None
    sources["sum_insured"] = "core"
    if sum_insured is None:
        sum_insured, sources["sum_insured"] = _decimal(documents.get("sum_insured")), "ID card"
    age = _age(documents, record, admission, sources, notes)
    if record is None:
        notes.append(
            "core system not consulted: the first policy start date is unknown, so the waiting "
            "periods (clauses 3.1 and 3.2) are not verified"
        )
    first_start = record.first_policy_start if record else None
    sources["first_policy_start"] = "core" if first_start else "not known"
    return Member(plan, sum_insured, age, first_start, sources, tuple(notes))


def _plan(
    documents: Mapping[str, str | None],
    record: PolicyRecord | None,
    plan_for: Callable[[str | None], str | None],
    sources: dict[str, str],
    notes: list[str],
) -> str | None:
    if record is not None:
        plan = plan_for(record.plan)
        if plan is not None:
            sources["plan"] = "core"
            return plan
        notes.append("the core's plan name matches no ruleset; the ID card's is used")
    plan = plan_for(documents.get("plan"))
    sources["plan"] = "ID card" if plan else "not found"
    return plan


def _age(
    documents: Mapping[str, str | None],
    record: PolicyRecord | None,
    admission: date | None,
    sources: dict[str, str],
    notes: list[str],
) -> int | None:
    """Age at admission: from the date of birth when known, else the age printed on documents."""
    born, source = (record.date_of_birth, "core") if record and record.date_of_birth else (None, "")
    if born is None and documents.get("date_of_birth"):
        born, source = date.fromisoformat(str(documents["date_of_birth"])), "ID card"
    printed = _int(documents.get("age"))
    if born is not None and admission is not None:
        age = age_on(born, admission)
        sources["age"] = f"date of birth ({source}) and admission date"
        if printed is not None and abs(printed - age) > 1:
            notes.append(f"documents print age {printed}; the date of birth gives {age}")
        return age
    if printed is not None:
        sources["age"] = "age printed on the claim documents"
        return printed
    if record is not None and record.age is not None:
        sources["age"] = "core (age today, not at admission)"
        return record.age
    sources["age"] = "not found"
    return None


def _decimal(text: str | None) -> Decimal | None:
    try:
        return Decimal(text) if text else None
    except InvalidOperation:
        return None


def _int(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() else None
