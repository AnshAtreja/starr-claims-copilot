"""impossible_dates: dates printed on a page in an order that cannot happen.

Only orders that are truly impossible count. A prescription or lab report outside the stay is
normal care before or after it, so flagging those would be a false alarm.

Reported only when a misread cannot explain it: both readers saw the two dates and no choice
between what they saw puts them right, or a second document prints the same two dates.
"""

from collections.abc import Iterator
from itertools import product

from claims_core.checks import QUERY_TEXT, ProblemCode
from claims_core.contract import DocType, FraudFlag
from claims_core.fraud.case import Case
from claims_core.readings import FieldReading, PageReading
from claims_core.resolve import DOC_NAMES
from claims_core.signals import Evidence, Signal

CODE, VERSION = FraudFlag.IMPOSSIBLE_DATES, "2"
DATED = (DocType.BILL, DocType.DISCHARGE_SUMMARY)
# (what must come first, what must not come before it, what the officer is told)
ORDER = (
    (
        "admission_date", "discharge_date",
        QUERY_TEXT[ProblemCode.DISCHARGE_BEFORE_ADMISSION][0],
    ),
    ("admission_date", "bill_date", "Bill dated before the admission"),
)  # fmt: skip


def detect(case: Case) -> Iterator[Signal]:
    for first, then, reason in ORDER:
        broken = [page for page in case.clear(*DATED) if _broken(page, first, then)]
        if any(_certain(page, first, then, broken) for page in broken):
            evidence = tuple(_shown(page, name) for page in broken for name in (first, then))
            yield Signal(CODE, VERSION, reason, evidence)
            return  # one wrong date breaks several orders: report the first


def _shown(page: PageReading, name: str) -> Evidence:
    label = f"{name.replace('_', ' ')} on the {DOC_NAMES[page.doc_type]}"
    return Evidence(label, page.value(name) or "", page.page_id, name)


def _broken(page: PageReading, first: str, then: str) -> bool:
    start, end = page.value(first), page.value(then)
    return start is not None and end is not None and end < start  # ISO dates sort as text


def _certain(page: PageReading, first: str, then: str, broken: list[PageReading]) -> bool:
    start, end = page.fields[first], page.fields[then]
    pair = (start.value, end.value)
    if any(o is not page and (o.value(first), o.value(then)) == pair for o in broken):
        return True  # a second document prints the same two dates
    return start.read_twice and end.read_twice and not _could_be_right(start, end)


def _could_be_right(start: FieldReading, end: FieldReading) -> bool:
    return any(b >= a for a, b in product(start.seen, end.seen))
