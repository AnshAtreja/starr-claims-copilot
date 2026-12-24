"""What adjudication needs, taken from the claim's resolved facts (resolve.py)."""

from datetime import date
from decimal import Decimal, InvalidOperation

from claims_core.adjudication import BillLine, Stay, Treatment
from claims_core.resolve import ClaimFacts

MEMBER_FIELDS = ("patient_name", "plan", "sum_insured", "date_of_birth", "age")


def bill_lines(facts: ClaimFacts) -> tuple[BillLine, ...]:
    """Every line of every distinct bill, in printed order (duplicate copies already set aside)."""
    return tuple(
        BillLine(bill.page_id, position, item.description, item.amount)
        for bill in facts.bills
        for position, item in enumerate(bill.line_items)
    )


def stay(facts: ClaimFacts) -> Stay:
    room = next((b for b in facts.bills if b.value("room_rate") or b.value("room_type")), None)
    return Stay(
        admission=_date(facts.value("admission_date")),
        discharge=_date(facts.value("discharge_date")),
        room_type=room.value("room_type") if room else None,
        room_rate=_decimal(room.value("room_rate")) if room else None,
        room_days=_int(room.value("room_days")) if room else None,
    )


def treatment(facts: ClaimFacts) -> Treatment:
    return Treatment(
        diagnosis=facts.value("diagnosis"),
        icd10=facts.value("icd10"),
        procedure=facts.value("procedure"),
        hospital=facts.value("hospital"),
    )


def says_day_care(facts: ClaimFacts) -> bool:
    return facts.value("day_care") is not None


def member_documents(facts: ClaimFacts) -> dict[str, str | None]:
    return {name: facts.value(name) for name in MEMBER_FIELDS}


def _date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _decimal(text: str | None) -> Decimal | None:
    try:
        return Decimal(text) if text else None
    except InvalidOperation:
        return None


def _int(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() else None
