"""What officers say about hospitals: kept for the next claim, and worked into those that wait."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from claims_core.adjudication import BillLine, ClaimInput, Stay, Treatment
from claims_core.citations import price_by_table
from claims_core.decision import decide
from claims_core.engine import adjudicate
from claims_core.member import Member
from claims_infra.db.adjudications_repo import save_adjudication
from claims_infra.db.audit import claim_events, verify_chain
from claims_infra.db.claims_repo import (
    PROCESS_CLAIM,
    ClaimRow,
    NetworkFrom,
    NewClaim,
    create_claim,
    get_claim,
    save_outcome,
    set_status,
)
from claims_infra.db.hospitals_repo import PostgresHospitalDirectory, set_network
from claims_infra.db.pool import Pool
from claims_infra.errors import NotWaitingError
from claims_infra.queue import JobQueue
from claims_infra.rulesets import load_rulebook

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

BOOK = load_rulebook(Path(__file__).resolve().parents[3] / "rulesets")
ASHA = "user:asha"
NEW_RULES, OLD_RULES = (
    date(2027, 1, 1),
    date(2026, 12, 31),
)  # admitted on the day they start, or before


async def arrived(conn: Any, external_id: str) -> UUID:
    claim = NewClaim(external_id, "STH1", "upload", None, str(uuid4()), [])
    return (await create_claim(conn, claim))[0]


async def waiting(
    conn: Any, external_id: str, hospital: str | None = "City Care Hospital", *,
    network: bool | None = None, said_by: NetworkFrom | None = None, admitted: date = NEW_RULES,
) -> UUID:  # fmt: skip
    """A claim that the worker has drafted: Rs 10,000 of medicines, under the rules of its date."""
    claim_id, ruleset = await arrived(conn, external_id), BOOK.ruleset("family", admitted)
    assert ruleset is not None
    bill = BillLine("bill.pdf#1", 0, "Pharmacy", Decimal(10000))
    line = price_by_table(bill, BOOK.terms, ruleset)
    assert line is not None
    inputs = ClaimInput(
        ruleset, BOOK.terms, Member("family", Decimal(500000), 40, None, {}),
        Stay(admitted, admitted + timedelta(days=2), None, None, None),
        Treatment("Viral fever", "B34.9", None, hospital), (line,), network=network,
    )  # fmt: skip
    result = adjudicate(inputs)
    draft = decide(result, inputs)
    saved = await save_adjudication(conn, claim_id, inputs, result, draft, {})
    await save_outcome(
        conn, claim_id, facts={"fields": {"hospital": {"value": hospital}}},
        result={"decision": draft.decision.value, "payable_amount": 1, "fraud_flags": []},
        draft=draft, adjudication_id=saved, network=(network, said_by),
    )  # fmt: skip
    await conn.execute(
        "update jobs set status = 'done' where payload ->> 'claim_id' = %s", (str(claim_id),)
    )
    return claim_id


async def look(conn: Any, claim_id: UUID) -> ClaimRow:
    claim = await get_claim(conn, claim_id)
    assert claim is not None
    return claim


def test_an_answer_is_kept_and_its_claim_goes_before_all_that_wait(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                asked = await waiting(conn, "CLM-T1")
                await arrived(conn, "CLM-T2")
                await set_network(conn, asked, network=False, actor=ASHA)
                claim = await look(conn, asked)
                assert (claim.status, claim.result) == ("received", None)  # its draft is gone
                assert (claim.network, claim.network_from) == (False, "officer")
                said = (await claim_events(conn, asked))[-1]
                assert (said.event_type, said.actor) == ("network_set", ASHA)
                assert said.payload == {"network": False, "hospital": "City Care Hospital"}
            next_job = await JobQueue(pool, [PROCESS_CLAIM], owner="test").lease()
            assert next_job is not None
            assert next_job.payload == {"claim_id": str(asked)}  # its officer is waiting
            hospitals = PostgresHospitalDirectory(pool)
            assert await hospitals.in_network("CITY CARE HOSPITAL.") is False
            assert await hospitals.in_network("Lakeside Hospital") is None

    asyncio.run(scenario())


def test_of_the_waiting_claims_only_those_that_depend_on_it_are_worked_out_again(
    db: PoolFactory,
) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asked = await waiting(conn, "CLM-T1")
            same = await waiting(conn, "CLM-T2", "City-Care Hospital")
            decided = await waiting(conn, "CLM-T3")
            await set_status(conn, decided, "decided")
            others = {
                "decided": decided,
                "another hospital": await waiting(conn, "CLM-T4", "Lakeside Hospital"),
                "its sender said": await waiting(conn, "CLM-T5", network=True),
                "an officer said": await waiting(conn, "CLM-T6", network=True, said_by="officer"),
                "today's rules": await waiting(conn, "CLM-T7", admitted=OLD_RULES),
            }
            before = {why: await look(conn, claim_id) for why, claim_id in others.items()}
            await set_network(conn, asked, network=False, actor=ASHA)

            again = await look(conn, same)
            # what is known about the hospital is looked up when it is worked out
            assert (again.status, again.network, again.network_from) == ("received", None, None)
            said = (await claim_events(conn, same))[-1]
            assert (said.event_type, said.payload["on_claim"]) == ("network_set", "CLM-T1")
            assert {why: await look(conn, i) for why, i in others.items()} == before
            assert await verify_chain(conn) is None

    asyncio.run(scenario())


def test_a_corrected_answer_reaches_the_claims_that_rested_on_the_first(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asked = await waiting(conn, "CLM-T1", network=False, said_by="officer")
            rested_on_it = await waiting(conn, "CLM-T2", network=False, said_by="hospital")
            await set_network(conn, asked, network=True, actor=ASHA)
            assert (await look(conn, rested_on_it)).status == "received"
            await conn.commit()
            assert await PostgresHospitalDirectory(pool).in_network("City Care Hospital") is True

    asyncio.run(scenario())


def test_without_a_name_the_answer_counts_for_this_claim_only(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asked, other = await waiting(conn, "CLM-T1", None), await waiting(conn, "CLM-T2", None)
            await set_network(conn, asked, network=False, actor=ASHA)
            assert (await look(conn, asked)).network is False
            assert (await look(conn, other)).status == "ready"
            assert await (await conn.execute("select 1 from hospitals")).fetchall() == []

    asyncio.run(scenario())


@pytest.mark.parametrize("status", ["received", "processing", "failed", "decided", "synced"])
def test_a_claim_that_does_not_wait_for_a_decision_is_left_alone(
    db: PoolFactory, status: str
) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await waiting(conn, "CLM-T1")
            await set_status(conn, claim_id, status)
            with pytest.raises(NotWaitingError):
                await set_network(conn, claim_id, network=False, actor=ASHA)

    asyncio.run(scenario())


def test_nothing_is_kept_when_the_claims_own_job_has_not_ended(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await waiting(conn, "CLM-T1")
            await conn.execute("update jobs set status = 'running'")
            with pytest.raises(NotWaitingError):
                await set_network(conn, claim_id, network=False, actor=ASHA)
            assert (await look(conn, claim_id)).status == "ready"
            assert await (await conn.execute("select 1 from hospitals")).fetchall() == []
            assert (await claim_events(conn, claim_id))[-1].event_type == "draft_decision"

    asyncio.run(scenario())
