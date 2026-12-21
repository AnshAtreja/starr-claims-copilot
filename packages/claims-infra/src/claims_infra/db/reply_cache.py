"""The record/replay cache in Postgres: a retried claim replays its model replies for free."""

from dataclasses import asdict
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from claims_infra.llm.types import Reply, Usage


class PostgresReplyCache:
    def __init__(self, pool: AsyncConnectionPool[Any]) -> None:
        self._pool = pool

    async def get(self, key: str) -> Reply | None:
        async with self._pool.connection() as conn:
            cursor = await conn.execute("select reply from llm_replies where key = %s", (key,))
            row = await cursor.fetchone()
        if row is None:
            return None
        data = row["reply"]
        return Reply(data["json_text"], Usage(**data["usage"]), data["latency_ms"], data["stop"])

    async def put(self, key: str, reply: Reply) -> None:
        payload = {"json_text": reply.json_text, "usage": asdict(reply.usage),
                   "latency_ms": reply.latency_ms, "stop": reply.stop}  # fmt: skip
        async with self._pool.connection() as conn:
            await conn.execute(
                "insert into llm_replies (key, reply) values (%s, %s) on conflict do nothing",
                (key, Jsonb(payload)),
            )
