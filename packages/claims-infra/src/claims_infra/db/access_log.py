"""Who signed in, and who looked at which claim (ADR-0023).

Looking changes nothing, so it is not in the audit log, from which nothing can be deleted. But the
claims are health data, so it has to be possible to say afterwards who has seen one.
"""

from typing import Any, Literal
from uuid import UUID

from psycopg import AsyncConnection

type Conn = AsyncConnection[dict[str, Any]]


async def log_session(conn: Conn, user_id: UUID, event: Literal["signed_in", "signed_out"]) -> None:
    await conn.execute("insert into access_log (user_id, event) values (%s, %s)", (user_id, event))


async def log_look(conn: Conn, user_id: UUID, claim_id: UUID) -> None:
    """Once per person and claim in twelve hours, not at every look."""
    await conn.execute(
        "insert into access_log (user_id, event, claim_id)"
        " select %(user)s, 'claim_opened', %(claim)s where not exists ("
        "   select 1 from access_log where claim_id = %(claim)s and user_id = %(user)s"
        "      and at > now() - interval '12 hours')",
        {"user": user_id, "claim": claim_id},
    )
