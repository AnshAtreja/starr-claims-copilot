"""An altered total is flagged only when neither reader's amounts make the bill add up."""

import pytest

from claims_core.checks import ProblemCode
from claims_core.contract import DocType, FraudFlag
from claims_core.fraud import total_mismatch

# As on CLM008: the lines come to 57,250 and the bill prints 97,250, a single digit apart.
LINES = [("Room rent", "40,000.00"), ("Pharmacy", "17,000.00"), ("Gloves", "250.00")]
PRINTED = {"printed_total": "97,250.00"}


def test_a_total_that_no_reading_explains_is_flagged_with_both_amounts(read, make_case) -> None:
    (signal,) = total_mismatch.detect(make_case(read(DocType.BILL, PRINTED, LINES)))
    assert signal.code is FraudFlag.TOTAL_MISMATCH
    assert signal.reason == "Bill total does not match its line items"  # as in gold CLM008
    assert [(e.value, e.field) for e in signal.evidence] == [
        ("INR 57,250", None), ("INR 97,250", "printed_total"),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("printed", "lines"),
    [
        (("97,250.00", "57,250.00"), LINES),  # OCR read the total that fits
        (("97,250.00", None), LINES),  # only one reader saw the total
        ("97,250.00", [("Room rent", ("40,000.00", "80,000.00")), *LINES[1:]]),
        ("97,250.00", [*LINES, ("Surgery", ("60,000.00", "40,000.00"))]),
        ("57,000.00", [*LINES[:2], ("Gloves", ("250.00", None))]),  # OCR saw no such line
        # one doubtful line alone does not explain the gap, but two together do
        ("99,250.00", [("Room rent", ("40,000.00", "80,000.00")),
                       ("Pharmacy", ("17,000.00", "19,000.00")), LINES[2]]),
    ],
)  # fmt: skip
def test_a_gap_that_a_misread_explains_is_not_called_fraud(read, make_case, printed, lines) -> None:
    case = make_case(read(DocType.BILL, {"printed_total": printed}, lines))
    assert list(total_mismatch.detect(case)) == []
    problems = {p.code for p in case.facts.problems}  # an officer still sees the claim
    assert ProblemCode.LINES_DIFFER_FROM_TOTAL in problems


def test_a_bill_read_by_one_reader_only_is_never_called_altered(read, make_case) -> None:
    lines = [(text, (amount, None)) for text, amount in LINES]
    case = make_case(read(DocType.BILL, {"printed_total": ("97,250.00", None)}, lines))
    assert list(total_mismatch.detect(case)) == []


def test_a_badly_read_page_accuses_no_one(read, make_case) -> None:
    lines = [(f"Item {n}", ("100.00", "101.00")) for n in range(30)]  # 2^30 possible sums
    case = make_case(read(DocType.BILL, {"printed_total": "97,250.00"}, lines))
    assert list(total_mismatch.detect(case)) == []


def test_a_bill_that_adds_up_is_fine(read, make_case) -> None:
    case = make_case(read(DocType.BILL, {"printed_total": "57,250.00"}, LINES))
    assert list(total_mismatch.detect(case)) == []
