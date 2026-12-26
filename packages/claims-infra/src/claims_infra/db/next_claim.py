"""Which claim an officer gets next, once they have decided one: the one that has waited longest of
those that nobody has opened, and that their filter of the queue lets through.

The server chooses and hands it out in one step, so officers who ask at the same moment get a claim
each and never the same one.
"""

from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from claims_infra.db.claims_repo import open_claim
from claims_infra.db.queue_view import QueueFilter, narrowed
from claims_infra.db.users_repo import User


async def open_next(
    conn: AsyncConnection[dict[str, Any]], wanted: QueueFilter, user: User
) -> UUID | None:
    """Opens the claim in the officer's name. None: somebody has opened every claim that fits."""
    async with conn.transaction():
        cursor = await conn.execute(
            f"select c.id from claims c where c.status = 'ready'{narrowed(wanted)}"
            # `skip locked`: another officer is being given that one just now.
            " order by c.created_at, c.id limit 1 for no key update of c skip locked",
            {"draft": wanted.draft, "search": wanted.search.strip()},
        )
        claim = await cursor.fetchone()
        if claim is None:
            return None
        await open_claim(conn, claim["id"], user_id=user.id, actor=user.actor)
    return UUID(str(claim["id"]))
