"""duplicate_bill: a bill that another claim presented first.

One matching value proves little: hospitals normally number bills in sequence, so a misread digit
can land on another patient's bill. The bill number therefore needs one more fact in common
(policy, stay or total). Without the number, which can be misread or changed, all three must match.

Only the later claim is flagged. Two copies of a bill inside one claim are ordinary paperwork and
are set aside earlier (resolve.py).
"""

from collections.abc import Iterator

from claims_core.bills import BillIdentity, EarlierBill
from claims_core.contract import FraudFlag
from claims_core.fraud.case import Case
from claims_core.normalise import similarity
from claims_core.policy import inr
from claims_core.signals import Evidence, Signal

CODE, VERSION = FraudFlag.DUPLICATE_BILL, "1"
SAME_HOSPITAL = 0.8  # one misread letter in "Apollo Lite Clinic" scores 0.94
NUMBER = "bill number"


def detect(case: Case) -> Iterator[Signal]:
    for presented in case.bills:
        for earlier in presented.earlier:  # oldest first, so the original claim is named
            shared = _in_common(presented.bill, earlier.bill)
            if len(shared) >= (2 if NUMBER in shared else 3):
                yield _signal(presented.bill, earlier, shared)
                break


def _in_common(bill: BillIdentity, other: BillIdentity) -> tuple[str, ...]:
    here, there = bill.hospital, other.hospital
    if here and there and similarity(here, there) < SAME_HOSPITAL:
        return ()
    facts = (
        (NUMBER, bill.bill_no, other.bill_no),
        ("policy", bill.policy_number, other.policy_number),
        ("stay", _stay(bill), _stay(other)),
        ("total", bill.total, other.total),
    )
    return tuple(name for name, a, b in facts if a is not None and a == b)


def _stay(bill: BillIdentity) -> tuple[object, object] | None:
    dates = (bill.admission, bill.discharge)
    return None if None in dates else dates


def _signal(bill: BillIdentity, earlier: EarlierBill, shared: tuple[str, ...]) -> Signal:
    evidence = [
        Evidence(NUMBER, bill.bill_no or "not read", bill.page_id, "bill_no"),
        Evidence("first presented by", earlier.claim_id),
        Evidence("same on both bills", ", ".join(shared)),
    ]
    if bill.total != earlier.bill.total:  # a copy with a changed amount
        evidence.append(Evidence("line items add up to", inr(bill.total), bill.page_id))
        evidence.append(Evidence("in the earlier claim", inr(earlier.bill.total)))
    reason = f"Bill already presented with claim {earlier.claim_id}"
    return Signal(CODE, VERSION, reason, tuple(evidence))
