"""Stored fraud signals: evidence points at database pages, a retry changes nothing, and the audit
log carries codes and versions but no names."""

import asyncio
import json
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import uuid4

from claims_core.contract import FraudFlag
from claims_core.signals import Evidence, Signal
from claims_infra.db.claims_repo import NewClaim, NewFile, create_claim
from claims_infra.db.pool import Pool
from claims_infra.db.signals_repo import save_signals

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

PAGES = {"card.pdf#1": uuid4(), "summary.pdf#1": uuid4()}
OTHER_NAME = Signal(
    FraudFlag.NAME_AGE_MISMATCH, "1", "Patient name differs between documents",
    (Evidence("name on the ID card", "Nisha Karve", "card.pdf#1", "member_name"),
     Evidence("name on the discharge summary", "Ravi Inamdar", "summary.pdf#1", "patient_name")),
)  # fmt: skip
COPY = Signal(FraudFlag.DUPLICATE_BILL, "1", "Bill already presented with claim CLM-A",
              (Evidence("first presented by", "CLM-A"),))  # fmt: skip


def test_signals_are_saved_once_and_replaced_when_they_change(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            files = [NewFile("bill.pdf", source_url="https://files.test/1")]
            claim_id, _ = await create_claim(
                conn, NewClaim("CLM-T1", "POL-T1", "seed", None, "signals-1", files)
            )

            async def stored() -> list[dict[str, object]]:
                cursor = await conn.execute(
                    "select code, evidence from fraud_signals where claim_id = %s"
                    " order by position", (claim_id,),
                )  # fmt: skip
                return await cursor.fetchall()

            async def audited() -> list[dict[str, object]]:
                cursor = await conn.execute(
                    "select payload from audit_events where event_type = 'fraud_signals'"
                    " order by id"
                )
                return [row["payload"] for row in await cursor.fetchall()]

            await save_signals(conn, claim_id, [], PAGES)
            assert await audited() == []  # nothing found is not an event

            for _ in range(2):  # the second time is a retry
                await save_signals(conn, claim_id, [OTHER_NAME], PAGES)
            (row,) = await stored()
            assert row["code"] == "name_age_mismatch"
            assert [e["page_id"] for e in row["evidence"]] == [str(p) for p in PAGES.values()]
            events = await audited()
            assert events == [{"signals": [{"code": "name_age_mismatch", "version": "1"}]}]
            assert "Karve" not in json.dumps(events)

            await save_signals(conn, claim_id, [COPY, OTHER_NAME], PAGES)
            assert [r["code"] for r in await stored()] == ["duplicate_bill", "name_age_mismatch"]
            assert len(await audited()) == 2

    asyncio.run(scenario())
