"""The same bill in a second claim is flagged; a neighbour's bill number is not."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from claims_core.bills import BillIdentity, EarlierBill
from claims_core.contract import DocType, FraudFlag
from claims_core.fraud import duplicate_bill

FIELDS = {
    "hospital": "Apollo Lite Clinic", "bill_no": "APO/2026/31199", "policy_number": "STH2409318",
    "admission_date": "2026-11-21", "discharge_date": "2026-11-27", "printed_total": "9,000.00",
}  # fmt: skip
LINES = [("Room rent", "6,000.00"), ("Pharmacy", "3,000.00")]
SAME = BillIdentity(
    "Apollo Lite Clinic", "APO/2026/31199", "STH2409318", date(2026, 11, 21), date(2026, 11, 27),
    Decimal(9000),
)  # fmt: skip


def detect(read, make_case, *earlier: EarlierBill):
    bill = read(DocType.BILL, FIELDS, LINES)
    return list(duplicate_bill.detect(make_case(bill, earlier=earlier)))


def test_the_same_bill_in_a_second_claim_names_the_first(read, make_case) -> None:
    first, second = EarlierBill("CLM-A", SAME), EarlierBill("CLM-B", SAME)
    (signal,) = detect(read, make_case, first, second)
    assert signal.code is FraudFlag.DUPLICATE_BILL
    assert signal.reason == "Bill already presented with claim CLM-A"
    shown = {e.label: (e.value, e.page_id, e.field) for e in signal.evidence}
    assert shown["bill number"] == ("APO/2026/31199", "bill#1", "bill_no")
    assert shown["same on both bills"][0] == "bill number, policy, stay, total"


@pytest.mark.parametrize("number", ["APO/2026/31190", None])
def test_a_changed_or_unread_number_does_not_hide_a_copy(read, make_case, number) -> None:
    assert detect(read, make_case, EarlierBill("CLM-A", replace(SAME, bill_no=number)))


def test_a_changed_amount_does_not_hide_a_copy_and_is_shown(read, make_case) -> None:
    (signal,) = detect(read, make_case, EarlierBill("CLM-A", replace(SAME, total=Decimal(7000))))
    amounts = [e.value for e in signal.evidence if e.label.startswith(("line items", "in the"))]
    assert amounts == ["INR 9,000", "INR 7,000"]


def test_a_shared_number_alone_may_be_a_misread_digit(read, make_case) -> None:
    neighbour = BillIdentity(
        "Apollo Lite Clinic", "APO/2026/31199", "STH2407160", date(2026, 11, 2),
        date(2026, 11, 5), Decimal(4100),
    )  # fmt: skip
    assert detect(read, make_case, EarlierBill("CLM-A", neighbour)) == []


def test_another_hospital_can_use_the_same_number_and_charge_the_same(read, make_case) -> None:
    elsewhere = replace(SAME, hospital="Sunrise Hospital", policy_number="STH2407160")
    assert detect(read, make_case, EarlierBill("CLM-A", elsewhere)) == []


def test_the_same_member_can_be_admitted_twice(read, make_case) -> None:
    readmitted = replace(SAME, bill_no="APO/2026/40210", admission=date(2026, 12, 2),
                         discharge=date(2026, 12, 8))  # fmt: skip
    assert detect(read, make_case, EarlierBill("CLM-A", readmitted)) == []
