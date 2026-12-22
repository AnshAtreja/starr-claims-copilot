"""Deterministic checks on what a page says (ARCHITECTURE section 6, validation).

A failed check on a bill sends the page to a stronger model for a second reading. If the second
reading confirms it, the document itself is inconsistent: evidence for a fraud flag, not a
reading error. Problem details carry amounts and field names only, never names or dates of birth.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from claims_core.contract import DocType
from claims_core.readings import PageReading


class ProblemCode(StrEnum):
    LINES_DIFFER_FROM_TOTAL = "lines_differ_from_total"  # printed total is not the line sum
    ROOM_LINE_DIFFERS = "room_line_differs"  # room rent line is not rate x days
    UNREADABLE_AMOUNT = "unreadable_amount"
    DISCHARGE_BEFORE_ADMISSION = "discharge_before_admission"
    DUPLICATE_BILL_DIFFERS = "duplicate_bill_differs"  # two copies of one bill disagree
    MISSING_FIELD = "missing_field"  # one of the brief's five fields is on no document


# Problems a second, stronger reading might fix (a misread digit); the rest are about the claim.
REREAD_ON = frozenset(
    {
        ProblemCode.LINES_DIFFER_FROM_TOTAL,
        ProblemCode.ROOM_LINE_DIFFERS,
        ProblemCode.UNREADABLE_AMOUNT,
    }
)


@dataclass(frozen=True)
class Problem:
    code: ProblemCode
    page_id: str | None  # None: about the claim, not one page
    detail: str


def check_page(reading: PageReading) -> tuple[Problem, ...]:
    problems = list(_check_dates(reading))
    if reading.doc_type is DocType.BILL:
        problems.extend(_check_bill(reading))
    return tuple(problems)


def _check_dates(reading: PageReading) -> list[Problem]:
    admitted, discharged = reading.value("admission_date"), reading.value("discharge_date")
    if admitted and discharged and discharged < admitted:  # ISO strings order like dates
        detail = "discharge date is earlier than admission date"
        return [Problem(ProblemCode.DISCHARGE_BEFORE_ADMISSION, reading.page_id, detail)]
    return []


def _check_bill(reading: PageReading) -> list[Problem]:
    page = reading.page_id
    if any(item.amount is None for item in reading.line_items):
        return [Problem(ProblemCode.UNREADABLE_AMOUNT, page, "a line amount could not be read")]
    problems: list[Problem] = []
    line_sum, printed = reading.line_sum(), _decimal(reading.value("printed_total"))
    if line_sum is not None and printed is not None and line_sum != printed:
        detail = f"lines add up to {line_sum}, printed total is {printed}"
        problems.append(Problem(ProblemCode.LINES_DIFFER_FROM_TOTAL, page, detail))
    room = _room_problem(reading)
    if room is not None:
        problems.append(room)
    return problems


def _room_problem(reading: PageReading) -> Problem | None:
    """The room rent line should be the printed daily rate times the printed number of days."""
    rate, days = _decimal(reading.value("room_rate")), _decimal(reading.value("room_days"))
    room = next((i for i in reading.line_items if "room" in i.description.casefold()), None)
    if rate is None or days is None or room is None or room.amount is None:
        return None
    if rate * days == room.amount:
        return None
    detail = f"room line {room.amount} is not {rate} x {days}"
    return Problem(ProblemCode.ROOM_LINE_DIFFERS, reading.page_id, detail)


def _decimal(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None
