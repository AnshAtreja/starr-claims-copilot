"""Saves the fraud signals of a claim, with the evidence an officer opens."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from claims_core.signals import Signal
from claims_infra.db.adjudication_codec import signal_json
from claims_infra.db.audit import append_event

type Conn = AsyncConnection[dict[str, Any]]


async def save_signals(
    conn: Conn, claim_id: UUID, signals: Sequence[Signal], page_ids: dict[str, UUID]
) -> None:
    """Replaces the claim's signals. A retry that finds the same ones changes and audits nothing."""
    new = [_with_page_ids(signal_json(signal), page_ids) for signal in signals]
    async with conn.transaction():
        if new == await _stored(conn, claim_id):
            return
        await conn.execute("delete from fraud_signals where claim_id = %s", (claim_id,))
        for position, s in enumerate(new):
            await conn.execute(
                "insert into fraud_signals (claim_id, position, code, detector_version, reason,"
                " evidence) values (%s, %s, %s, %s, %s, %s)",
                (claim_id, position, s["code"], s["version"], s["reason"], Jsonb(s["evidence"])),
            )
        await append_event(
            conn, actor="system:worker", event_type="fraud_signals",
            payload={"signals": [{"code": s["code"], "version": s["version"]} for s in new]},
            claim_id=claim_id,
        )  # fmt: skip


async def _stored(conn: Conn, claim_id: UUID) -> list[dict[str, Any]]:
    cursor = await conn.execute(
        "select code, detector_version as version, reason, evidence from fraud_signals"
        " where claim_id = %s order by position",
        (claim_id,),
    )
    return await cursor.fetchall()


def _with_page_ids(signal: dict[str, Any], page_ids: dict[str, UUID]) -> dict[str, Any]:
    """The database's page ids in place of the pipeline's page keys."""
    evidence = [
        {**item, "page_id": str(page_ids[item["page_id"]]) if item["page_id"] else None}
        for item in signal["evidence"]
    ]
    return {**signal, "evidence": evidence}
