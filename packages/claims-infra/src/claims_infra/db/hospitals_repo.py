"""Which hospitals are in the insurer's network, as officers have said (CR-001).

An officer is asked about a hospital once. The answer is kept, and every waiting claim whose amount
depends on it is worked out again: the one it was given on first, because its officer is waiting.
"""

from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from claims_core.normalise import hospital_key
from claims_core.rules.non_network_co_pay import RULE_ID
from claims_infra.db.audit import append_event
from claims_infra.db.claims_repo import work_out_again
from claims_infra.errors import NotWaitingError

type Conn = AsyncConnection[dict[str, Any]]

_ONE_ANSWER_AT_A_TIME = 7_403_224

# Waiting claims whose amount rests on what is known about their hospital, or on nobody knowing.
_DEPENDENT = """
select c.id, c.facts #>> '{fields,hospital,value}' as hospital
  from claims c join adjudications a on a.id = c.adjudication_id
 where c.status in ('ready', 'in_review') and c.id <> %(claim)s
   and (c.network is null or (c.network_from = 'hospital' and c.network <> %(network)s))
   and jsonb_path_exists(a.steps || a.findings, '$[*] ? (@.rule_id == $rule)',
                         jsonb_build_object('rule', %(rule)s::text))
 order by c.id for no key update of c
"""


class PostgresHospitalDirectory:
    """Implements claims_core.ports.HospitalDirectory."""

    def __init__(self, pool: AsyncConnectionPool[Any]) -> None:
        self._pool = pool

    async def in_network(self, hospital: str) -> bool | None:
        async with self._pool.connection() as conn:
            cursor = await conn.execute(
                "select network from hospitals where key = %s", (hospital_key(hospital),)
            )
            row = await cursor.fetchone()
        return bool(row["network"]) if row else None  # a name without a letter is never kept


async def set_network(conn: Conn, claim_id: UUID, *, network: bool, actor: str) -> None:
    """Every claim is locked before the first audit event is written, as everywhere: two people who
    write at the same moment then wait for each other in one order only."""
    async with conn.transaction():
        await conn.execute("select pg_advisory_xact_lock(%s)", (_ONE_ANSWER_AT_A_TIME,))
        claim = await _lock_waiting(conn, claim_id)
        hospital, others = claim["hospital"] or "", []
        if hospital_key(hospital):
            others = await _lock_dependent(conn, claim_id, hospital, network)
            await _remember(conn, hospital, network, actor)
        if not await work_out_again(conn, claim_id, network=(network, "officer"), first=True):
            raise NotWaitingError("the claim is still being processed")
        again = [c for c in others if await work_out_again(conn, c, network=(None, None))]
        said = {"network": network, "hospital": hospital or None}
        await _tell(conn, claim_id, actor, said)
        for other in again:
            await _tell(conn, other, actor, {**said, "on_claim": claim["external_id"]})


async def _tell(conn: Conn, claim_id: UUID, actor: str, said: dict[str, Any]) -> None:
    await append_event(conn, actor=actor, event_type="network_set", claim_id=claim_id, payload=said)


async def _lock_waiting(conn: Conn, claim_id: UUID) -> dict[str, Any]:
    cursor = await conn.execute(
        "select external_id, status, facts #>> '{fields,hospital,value}' as hospital"
        " from claims where id = %s for no key update",
        (claim_id,),
    )
    claim = await cursor.fetchone()
    if claim is None or claim["status"] not in ("ready", "in_review"):
        raise NotWaitingError("the claim does not wait for a decision")
    return claim


async def _remember(conn: Conn, hospital: str, network: bool, actor: str) -> None:
    await conn.execute(
        "insert into hospitals (key, name, network, set_by) values (%s, %s, %s, %s)"
        " on conflict (key) do update set name = excluded.name, network = excluded.network,"
        " set_by = excluded.set_by, set_at = now()",
        (hospital_key(hospital), hospital, network, actor),
    )


async def _lock_dependent(conn: Conn, claim_id: UUID, hospital: str, network: bool) -> list[UUID]:
    cursor = await conn.execute(
        _DEPENDENT, {"claim": claim_id, "network": network, "rule": RULE_ID}
    )
    key = hospital_key(hospital)
    return [row["id"] for row in await cursor.fetchall()
            if row["hospital"] and hospital_key(row["hospital"]) == key]  # fmt: skip
