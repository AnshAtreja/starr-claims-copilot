"""The bill register in Postgres (implements claims_core.ports.BillRegister).

The claim that presented a bill first keeps the lower id, and only the later one hears about the
other. Two claims with the same bill can be processed at the same moment, so bills are registered
one claim at a time: ids then follow the order of the commits, and the later claim always sees
the earlier one.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from claims_core.bills import BillIdentity, EarlierBill, PresentedBill

type Conn = AsyncConnection[dict[str, Any]]

_REGISTER_LOCK = 7_403_223


class PostgresBillRegister:
    def __init__(self, pool: AsyncConnectionPool[Any]) -> None:
        self._pool = pool

    async def present(self, claim_id: str, bills: Sequence[BillIdentity]) -> list[PresentedBill]:
        presented: list[PresentedBill] = []
        async with self._pool.connection() as conn, conn.transaction():
            await conn.execute("select pg_advisory_xact_lock(%s)", (_REGISTER_LOCK,))
            for position, bill in enumerate(bills):
                place = await _place(conn, claim_id, position, bill)
                presented.append(PresentedBill(bill, await _earlier(conn, claim_id, bill, place)))
        return presented


async def _place(conn: Conn, claim_id: str, position: int, bill: BillIdentity) -> int:
    """The bill's id. A bill presented again keeps it and takes the new reading's values."""
    cursor = await conn.execute(
        "insert into bill_register (claim_id, position, hospital, bill_no, policy_number,"
        " admission, discharge, total) values (%s, %s, %s, %s, %s, %s, %s, %s)"
        " on conflict (claim_id, position) do update set hospital = excluded.hospital,"
        " bill_no = excluded.bill_no, policy_number = excluded.policy_number,"
        " admission = excluded.admission, discharge = excluded.discharge, total = excluded.total"
        " returning id",
        (claim_id, position, bill.hospital, bill.bill_no, bill.policy_number, bill.admission,
         bill.discharge, bill.total),
    )  # fmt: skip
    row = await cursor.fetchone()
    assert row is not None, "the upsert returns the row"
    return int(row["id"])


async def _earlier(
    conn: Conn, claim_id: str, bill: BillIdentity, place: int
) -> tuple[EarlierBill, ...]:
    """Bills worth comparing; claims_core.fraud.duplicate_bill decides whether they are the same."""
    cursor = await conn.execute(
        "select claim_id, hospital, bill_no, policy_number, admission, discharge, total"
        " from bill_register where id < %s and claim_id <> %s and (bill_no = %s"
        " or (policy_number = %s and admission = %s and discharge = %s)) order by id",
        (place, claim_id, bill.bill_no, bill.policy_number, bill.admission, bill.discharge),
    )
    return tuple(_bill(row) for row in await cursor.fetchall())


def _bill(row: dict[str, Any]) -> EarlierBill:
    total = Decimal(row["total"]) if row["total"] is not None else None
    identity = BillIdentity(row["hospital"], row["bill_no"], row["policy_number"],
                            row["admission"], row["discharge"], total)  # fmt: skip
    return EarlierBill(row["claim_id"], identity)
