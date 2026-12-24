"""Model-call records per claim. The gateway is shared by all claims a worker processes at once,
so each call is filed under the claim whose task made it (a context variable set per job)."""

from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from uuid import UUID

from claims_infra.db.pool import Pool
from claims_infra.llm.gateway import LlmCall

current_claim: ContextVar[UUID | None] = ContextVar("current_claim", default=None)


class ClaimCallSink:
    def __init__(self) -> None:
        self._calls: defaultdict[UUID | None, list[LlmCall]] = defaultdict(list)

    def record(self, call: LlmCall) -> None:
        self._calls[current_claim.get()].append(call)

    def take(self, claim_id: UUID) -> list[LlmCall]:
        """The claim's calls so far, removed from the sink (the worker writes them to llm_calls)."""
        return self._calls.pop(claim_id, [])


@asynccontextmanager
async def calls_filed(pool: Pool, sink: ClaimCallSink, claim_id: UUID) -> AsyncIterator[None]:
    """Model calls made inside end up in llm_calls under the claim, also when the work fails."""
    token = current_claim.set(claim_id)
    try:
        yield
    finally:
        await _write(pool, claim_id, sink.take(claim_id))
        current_claim.reset(token)


async def _write(pool: Pool, claim_id: UUID, calls: list[LlmCall]) -> None:
    if not calls:
        return
    async with pool.connection() as conn:
        for c in calls:
            await conn.execute(
                "insert into llm_calls (claim_id, task, model, region, prompt_version, outcome,"
                " cost_usd, latency_ms, detail) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (claim_id, c.task, c.model, c.region, c.prompt_version, c.outcome, c.cost_usd,
                 c.latency_ms, c.detail),
            )  # fmt: skip
