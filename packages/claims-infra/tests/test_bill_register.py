"""What every bill register must do, checked on both: a bill belongs to the claim that presented it
first, however often and in whatever order claims are processed."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from claims_core.bills import BillIdentity, PresentedBill
from claims_core.ports import BillRegister
from claims_infra.bills import InMemoryBillRegister
from claims_infra.db.bills_repo import PostgresBillRegister

type Scenario = Callable[[BillRegister], Awaitable[None]]

BILL = BillIdentity(
    "Apollo Lite Clinic", "APO/2026/31199", "STH2409318", date(2026, 11, 21), date(2026, 11, 27),
    Decimal("9000.00"),
)  # fmt: skip


@pytest.fixture(params=["in memory", "Postgres"])
def play(request: pytest.FixtureRequest) -> Callable[[Scenario], None]:
    """Runs a scenario against an empty register of each kind."""
    db = request.getfixturevalue("db") if request.param == "Postgres" else None

    async def start(scenario: Scenario) -> None:
        if db is None:
            await scenario(InMemoryBillRegister())
            return
        async with db() as pool:
            await scenario(PostgresBillRegister(pool))

    return lambda scenario: asyncio.run(start(scenario))


def claims(presented: PresentedBill) -> list[str]:
    return [earlier.claim_id for earlier in presented.earlier]


def test_only_the_later_claim_hears_about_the_other(play) -> None:
    async def scenario(register: BillRegister) -> None:
        (first,) = await register.present("CLM-A", [BILL])
        (second,) = await register.present("CLM-B", [BILL])
        assert (claims(first), claims(second)) == ([], ["CLM-A"])
        assert second.earlier[0].bill == BILL  # every value survives storage
        (again,) = await register.present("CLM-A", [BILL])  # a retry, or the claim sent again
        assert claims(again) == []

    play(scenario)


def test_a_better_reading_replaces_the_values_but_keeps_the_place(play) -> None:
    misread = replace(BILL, bill_no="APO/2026/31190", total=Decimal("9800.00"))

    async def scenario(register: BillRegister) -> None:
        await register.present("CLM-A", [misread])
        await register.present("CLM-B", [BILL])
        (reread,) = await register.present("CLM-A", [BILL])
        assert claims(reread) == []  # still the first to present it, so never the copy
        (third,) = await register.present("CLM-C", [BILL])
        assert [(e.claim_id, e.bill.bill_no) for e in third.earlier] == [
            ("CLM-A", BILL.bill_no), ("CLM-B", BILL.bill_no),
        ]  # fmt: skip

    play(scenario)


def test_a_bill_is_found_by_its_stay_when_the_number_was_not_read(play) -> None:
    async def scenario(register: BillRegister) -> None:
        await register.present("CLM-A", [replace(BILL, bill_no=None, hospital=None, total=None)])
        (second,) = await register.present("CLM-B", [BILL])
        assert claims(second) == ["CLM-A"]

    play(scenario)


def test_a_claims_own_bills_are_not_compared_with_each_other(play) -> None:
    pharmacy = replace(BILL, bill_no="APO/2026/31200")

    async def scenario(register: BillRegister) -> None:
        presented = await register.present("CLM-A", [BILL, pharmacy])
        assert [claims(bill) for bill in presented] == [[], []]

    play(scenario)


def test_claims_processed_at_the_same_moment_still_have_one_first(play) -> None:
    async def scenario(register: BillRegister) -> None:
        results = await asyncio.gather(*(register.present(f"CLM-{n}", [BILL]) for n in range(8)))
        seen = sorted(len(claims(presented)) for (presented,) in results)
        assert seen == list(range(8))  # one saw none, the next saw one, and so on

    play(scenario)
