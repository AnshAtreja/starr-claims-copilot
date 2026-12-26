"""The answer_question job: what an officer asks about a claim, answered from that claim alone.

Questions have a lane of their own beside the claims, in the same process: somebody who asks does
not wait until the claims before them have been read.
"""

import asyncio
from functools import partial
from uuid import UUID

from claims_core.chat.answer import prove
from claims_core.ports import ClaimChat
from claims_infra.db.chat_view import load_material
from claims_infra.db.questions_repo import (
    ANSWER_QUESTION,
    earlier_exchanges,
    get_question,
    give_up,
    save_answer,
)
from claims_infra.errors import LlmConfigError, NotAskableError
from claims_infra.queue import Job, JobQueue
from claims_worker.calls import calls_filed
from claims_worker.jobs import Failure, owner_name, serve
from claims_worker.live_answer import LiveAnswer
from claims_worker.process import WorkerContext

AT_ONCE = 2
LIMIT_S = 120.0  # the two models on the route get 45 seconds each
LEASE_S = 30  # after a restart, the question that was in hand is taken up this soon


async def serve_questions(ctx: WorkerContext, chat: ClaimChat | None, stop: asyncio.Event) -> None:
    """`chat` is None in a worker without a model. The API should then take no questions; one that
    comes all the same is closed at once, so that nobody waits for an answer."""
    await serve(
        JobQueue(ctx.pool, [ANSWER_QUESTION], owner=owner_name(), lease_s=LEASE_S),
        partial(answer_question, ctx=ctx, chat=chat), partial(mark_unanswered, ctx=ctx),
        at_once=AT_ONCE, poll_s=ctx.settings.worker_poll_seconds, stop=stop, limit_s=LIMIT_S,
    )  # fmt: skip


async def answer_question(job: Job, ctx: WorkerContext, chat: ClaimChat | None) -> None:
    if chat is None:
        raise LlmConfigError("this worker has no model")  # not tried again
    async with ctx.pool.connection() as conn:
        asked = await get_question(conn, UUID(str(job.payload["question_id"])))
        if asked is None or asked.closed:
            return  # idempotent: a job that is delivered twice answers once
        material = await load_material(conn, asked.claim_id, ctx.deps.rulebook)
        earlier = await earlier_exchanges(conn, asked)
    if material is None:  # tried again in a moment
        raise NotAskableError("the claim is being worked out again")
    pictures = material.pictures

    async def picture(page_id: str) -> bytes:
        return await ctx.storage.get(pictures[page_id])

    live = LiveAnswer(ctx.pool, asked, material.sources)
    async with calls_filed(ctx.pool, ctx.sink, asked.claim_id):
        proposal = await chat.answer(asked.question, material.sources, picture, earlier, live)
    answer = prove(proposal, material.sources, asked.question)
    async with ctx.pool.connection() as conn:
        await save_answer(conn, asked, answer, proposal, material.adjudication_id)


async def mark_unanswered(job: Job, _: Failure, ctx: WorkerContext) -> None:
    async with ctx.pool.connection() as conn:
        asked = await get_question(conn, UUID(str(job.payload["question_id"])))
        if asked is not None:
            await give_up(conn, asked)
