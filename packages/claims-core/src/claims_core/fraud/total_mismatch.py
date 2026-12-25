"""total_mismatch: a bill whose printed total is not the sum of its lines.

The hard part is telling an altered bill from a misread one: CLM008 prints 97,250 for lines worth
57,250, a single digit apart. So the signal needs both readers to have seen the total, and no
choice between the amounts they saw may make the bill add up. Whichever reader you believe, the
bill is wrong.
"""

from collections.abc import Iterator
from decimal import Decimal

from claims_core.checks import QUERY_TEXT, ProblemCode
from claims_core.contract import DocType, FraudFlag
from claims_core.fraud.case import Case
from claims_core.normalise import parse_amount
from claims_core.policy import inr
from claims_core.readings import LineItem, PageReading
from claims_core.signals import Evidence, Signal

CODE, VERSION = FraudFlag.TOTAL_MISMATCH, "2"
MAX_DOUBTFUL_LINES = 12  # beyond this the page was read too badly to accuse anyone


def detect(case: Case) -> Iterator[Signal]:
    suspects = {
        problem.page_id
        for problem in case.facts.problems
        if problem.code is ProblemCode.LINES_DIFFER_FROM_TOTAL
    }
    for bill in case.clear(DocType.BILL):
        if bill.page_id in suspects and not _a_misread_explains(bill):
            printed = Decimal(bill.value("printed_total") or 0)
            evidence = (
                Evidence("line items add up to", inr(bill.line_sum()), bill.page_id),
                Evidence("printed total", inr(printed), bill.page_id, "printed_total"),
            )
            reason = QUERY_TEXT[ProblemCode.LINES_DIFFER_FROM_TOTAL][0]
            yield Signal(CODE, VERSION, reason, evidence)


def _a_misread_explains(bill: PageReading) -> bool:
    total = bill.fields["printed_total"]
    doubtful = sum(len(_amounts_seen(item)) > 1 for item in bill.line_items)
    if not total.read_twice or doubtful > MAX_DOUBTFUL_LINES:
        return True
    sums = {Decimal(0)}
    for item in bill.line_items:
        sums = {so_far + amount for so_far in sums for amount in _amounts_seen(item)}
    return any(Decimal(seen) in sums for seen in total.seen)


def _amounts_seen(item: LineItem) -> set[Decimal]:
    """What the readers make of a line: one amount if they agree. A line only one of them found
    may not be there at all, so it counts as its amount or as nothing."""
    amounts = {item.amount or Decimal(0)}
    if not item.method.twice:
        other = parse_amount(item.alternative) if item.alternative else None
        amounts.add(other or Decimal(0))
    return amounts
