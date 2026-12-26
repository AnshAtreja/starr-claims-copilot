"""Who is insured, on what plan, for how much: the member snapshot adjudication reads.

The core system (`GetPolicy`) is the system of record. When it is not connected or does not
answer, the claim's ID card gives the plan, sum insured and date of birth. The first policy start
date exists only in the core, so without it waiting periods are recorded as not verified.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from claims_core.checks import Problem, ProblemCode
from claims_core.normalise import same_person
from claims_core.unanswered import NO_ANSWER_FROM_CORE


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


class NoRecord(StrEnum):
    """Why there is no record from the core, as the officer reads it."""

    NOT_ASKED = "core system not consulted"
    NO_ANSWER = NO_ANSWER_FROM_CORE
    UNKNOWN_POLICY = "the core system has no policy with this number"


type Found = PolicyRecord | NoRecord
type Documents = Mapping[str, str | None]  # the claim's resolved values (inputs.MEMBER_FIELDS)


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


def policy_problems(found: Found, patient: str | None) -> tuple[Problem, ...]:
    """What the core's answer says against the claim. An officer must look before anything is
    paid: the number may be mistyped, or the policy somebody else's."""
    if found is NoRecord.UNKNOWN_POLICY:
        return (Problem(ProblemCode.POLICY_NOT_FOUND, None, found.value),)
    if isinstance(found, PolicyRecord) and _is_another_person(found, patient):
        detail = "the core system's member is not the patient on the documents"
        return (Problem(ProblemCode.OTHER_MEMBER, None, detail),)
    return ()


def resolve_member(
    documents: Documents,
    found: Found,
    *,
    plan_for: Callable[[str | None], str | None],
    admission: date | None,
) -> Member:
    sources: dict[str, str] = {}
    notes: list[str] = []
    record = found if isinstance(found, PolicyRecord) else None
    if isinstance(found, NoRecord):
        notes.append(
            f"{found.value}: the first policy start date is unknown, so the waiting "
            "periods (clauses 3.1 and 3.2) are not verified"
        )
    plan = _plan(documents, record, plan_for, sources, notes)
    sum_insured = _sum_insured(documents, record, sources, notes)
    # The plan, sum insured and start date are the policy's. The birth date is the member's, so it
    # says nothing about a patient who is somebody else.
    own = (
        record if record and not _is_another_person(record, documents.get("patient_name")) else None
    )
    age = _age(documents, own, admission, sources, notes)
    first_start = record.first_policy_start if record else None
    sources["first_policy_start"] = "core" if first_start else "not known"
    return Member(plan, sum_insured, age, first_start, sources, tuple(notes))


def _is_another_person(record: PolicyRecord, patient: str | None) -> bool:
    names_known = bool(record.member_name and patient)
    return names_known and not same_person(record.member_name, patient or "")


def _plan(
    documents: Documents,
    record: PolicyRecord | None,
    plan_for: Callable[[str | None], str | None],
    sources: dict[str, str],
    notes: list[str],
) -> str | None:
    printed = plan_for(documents.get("plan"))
    plan = plan_for(record.plan) if record else None
    if plan is not None:
        sources["plan"] = "core"
        if printed not in (None, plan):
            notes.append("the ID card shows another plan; the core system's is used")
        return plan
    if record is not None:
        notes.append("the core's plan name matches no ruleset; the ID card's is used")
    sources["plan"] = "ID card" if printed else "not found"
    return printed


def _sum_insured(
    documents: Documents, record: PolicyRecord | None, sources: dict[str, str], notes: list[str]
) -> Decimal | None:
    printed = _decimal(documents.get("sum_insured"))
    if record is None or record.sum_insured is None:
        sources["sum_insured"] = "ID card" if printed is not None else "not found"
        return printed
    sources["sum_insured"] = "core"
    if printed not in (None, record.sum_insured):
        notes.append("the ID card shows another sum insured; the core system's is used")
    return record.sum_insured


def _age(
    documents: Documents,
    record: PolicyRecord | None,
    admission: date | None,
    sources: dict[str, str],
    notes: list[str],
) -> int | None:
    """Age at admission: from the date of birth when known, else the age printed on documents."""
    born, source = (record.date_of_birth, "core") if record and record.date_of_birth else (None, "")
    printed_birth = documents.get("date_of_birth")
    on_card = date.fromisoformat(printed_birth) if printed_birth else None
    if born is None:
        born, source = on_card, "ID card"
    elif on_card not in (None, born):
        notes.append("the ID card shows another date of birth; the core system's is used")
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
