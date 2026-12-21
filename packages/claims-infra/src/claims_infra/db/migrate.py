"""Apply db/migrations/*.sql in order, once each. Safe to run from every process at start-up:
an advisory lock makes concurrent runs wait, and applied versions are recorded."""

from pathlib import Path
from typing import Any

from psycopg import AsyncConnection

MIGRATIONS = Path(__file__).parent / "migrations"
_LOCK_ID = 7_403_221  # any constant shared by every process running migrations


async def migrate(conn: AsyncConnection[dict[str, Any]]) -> list[str]:
    """The versions applied by this call (empty when the schema is already current)."""
    applied_now: list[str] = []
    async with conn.transaction():
        await conn.execute("select pg_advisory_xact_lock(%s)", (_LOCK_ID,))
        await conn.execute(
            "create table if not exists schema_migrations ("
            " version text primary key, applied_at timestamptz not null default now())"
        )
        cursor = await conn.execute("select version from schema_migrations")
        done = {str(row["version"]) for row in await cursor.fetchall()}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.stem in done:
                continue
            await conn.execute(path.read_text(encoding="utf-8"))
            await conn.execute("insert into schema_migrations (version) values (%s)", (path.stem,))
            applied_now.append(path.stem)
    return applied_now
