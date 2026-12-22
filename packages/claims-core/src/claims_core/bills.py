"""The few facts that identify a hospital bill, so the same bill can be spotted in another claim."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from claims_core.normalise import code_key, parse_date
from claims_core.readings import PageReading
from claims_core.resolve import ClaimFacts


@dataclass(frozen=True)
class BillIdentity:
    hospital: str | None
    bill_no: str | None
    policy_number: str | None
    admission: date | None
    discharge: date | None
    total: Decimal | None  # the sum of the lines, as the claim is billed
    page_id: str | None = None  # None for a bill of another claim


@dataclass(frozen=True)
class EarlierBill:
    """A bill that another claim presented first."""

    claim_id: str
    bill: BillIdentity


@dataclass(frozen=True)
class PresentedBill:
    """One of this claim's bills, with bills presented before it that may be the same one."""

    bill: BillIdentity
    earlier: tuple[EarlierBill, ...] = ()  # oldest first


def bill_identities(facts: ClaimFacts, policy_number: str | None) -> tuple[BillIdentity, ...]:
    """One per distinct bill; copies inside the claim are already set aside (resolve.py)."""
    policy = policy_number or facts.value("policy_number")
    return tuple(_identity(bill, code_key(policy) if policy else None) for bill in facts.bills)


def _identity(bill: PageReading, policy: str | None) -> BillIdentity:
    return BillIdentity(
        hospital=bill.value("hospital"),
        bill_no=bill.value("bill_no"),
        policy_number=policy,
        admission=parse_date(bill.value("admission_date") or ""),
        discharge=parse_date(bill.value("discharge_date") or ""),
        total=bill.line_sum(),
        page_id=bill.page_id,
    )
