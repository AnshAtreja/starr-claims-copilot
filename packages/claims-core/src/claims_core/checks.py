"""Deterministic checks on what a page says (ARCHITECTURE section 6, validation).

A failed check on a bill sends the page to a stronger model for a second reading. A problem that
is still there sends the claim to an officer; the fraud detectors decide whether it is more than a
misread. Problem details carry amounts and field names only, never names or dates of birth.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from claims_core.contract import DocType
from claims_core.policy import inr
from claims_core.readings import PageReading


class ProblemCode(StrEnum):
    LINES_DIFFER_FROM_TOTAL = "lines_differ_from_total"  # printed total is not the line sum
    ROOM_LINE_DIFFERS = "room_line_differs"  # room rent line is not rate x days
    TOTAL_IN_DOUBT = "total_in_doubt"  # on a bill in Hindi, not read alike by two readers
    UNREADABLE_AMOUNT = "unreadable_amount"
    DISCHARGE_BEFORE_ADMISSION = "discharge_before_admission"
    DUPLICATE_BILL_DIFFERS = "duplicate_bill_differs"  # two copies of one bill disagree
    MISSING_FIELD = "missing_field"  # one of the brief's five fields is on no document
    POLICY_NOT_FOUND = "policy_not_found"  # the core system does not know the claim's policy
    OTHER_MEMBER = "other_member"  # it does, and the policy is another person's


# Problems a second, stronger reading might fix (a misread digit); the rest are about the claim.
REREAD_ON = frozenset(
    {
        ProblemCode.LINES_DIFFER_FROM_TOTAL,
        ProblemCode.ROOM_LINE_DIFFERS,
        ProblemCode.UNREADABLE_AMOUNT,
    }
)


# What an officer is told about each problem, and the clause that covers it.
QUERY_TEXT: dict[ProblemCode, tuple[str, str | None]] = {
    ProblemCode.LINES_DIFFER_FROM_TOTAL: ("Bill total does not match its line items", "7.4"),
    ProblemCode.DISCHARGE_BEFORE_ADMISSION: (
        "Discharge date before admission date on documents", "7.4",
    ),
    ProblemCode.ROOM_LINE_DIFFERS: ("Room rent line is not the daily rate times the days", "7.4"),
    ProblemCode.DUPLICATE_BILL_DIFFERS: ("Two copies of the bill do not match", "7.4"),
    ProblemCode.TOTAL_IN_DOUBT: ("The printed total could not be read for certain", None),
    ProblemCode.UNREADABLE_AMOUNT: ("A bill amount could not be read", None),
    ProblemCode.MISSING_FIELD: ("A required field is missing from the documents", None),
    ProblemCode.POLICY_NOT_FOUND: ("The core system has no policy with this number", None),
    ProblemCode.OTHER_MEMBER: ("The policy is another member's in the core system", None),
}  # fmt: skip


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
        detail = f"the lines add up to {inr(line_sum)}, the printed total is {inr(printed)}"
        problems.append(Problem(ProblemCode.LINES_DIFFER_FROM_TOTAL, page, detail))
    if total_in_doubt(reading):
        detail = "two readers do not agree on the printed total"
        problems.append(Problem(ProblemCode.TOTAL_IN_DOUBT, page, detail))
    room = _room_problem(reading)
    if room is not None:
        problems.append(room)
    return problems


def total_in_doubt(bill: PageReading) -> bool:
    """Whether nobody can say that a bill in Hindi adds up. OCR cannot read it, and a model that
    misreads a line may misread the total to match: with 5,480 as 5,300 went 18,830 as 18,650. So
    one model's total proves nothing, even if the lines add up to it."""
    total = bill.fields.get("printed_total")
    return bill.in_hindi and total is not None and not total.method.twice


def _room_problem(reading: PageReading) -> Problem | None:
    """The room rent line should be the printed daily rate times the printed number of days."""
    rate, days = _decimal(reading.value("room_rate")), _decimal(reading.value("room_days"))
    room = next((i for i in reading.line_items if "room" in i.description.casefold()), None)
    if rate is None or days is None or room is None or room.amount is None:
        return None
    if rate * days == room.amount:
        return None
    detail = f"the line says {inr(room.amount)}, not {inr(rate)} x {days} days"
    return Problem(ProblemCode.ROOM_LINE_DIFFERS, reading.page_id, detail)


def _decimal(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None
