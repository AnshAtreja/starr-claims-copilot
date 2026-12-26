"""What officers ask about a claim, and what they were shown for it (ADR-0016).

A question is a job for the worker, because only the worker can reach a model. A claim has one open
question at a time: the next one may build on its answer. The audit log gets who asked and what
became of it, never the words.
"""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from claims_core.chat.answer import Answer, Exchange, Proposal, Statement
from claims_core.chat.quotes import Quote, Standing
from claims_core.chat.sources import MOST_PAGES, Page, PassageKind
from claims_core.chat.steps import Step
from claims_infra.db.audit import append_event
from claims_infra.db.users_repo import User
from claims_infra.errors import NotAskableError
from claims_infra.queue import enqueue

type Conn = AsyncConnection[dict[str, Any]]

ANSWER_QUESTION = "answer_question"
ATTEMPTS = 2  # somebody is waiting: after the second failure they are told so
REMEMBERED = 5  # earlier questions that go along with a new one


@dataclass(frozen=True)
class Asked:
    id: UUID
    claim_id: UUID
    question: str
    asked_at: datetime
    closed: bool  # it has its answer, or was given up


async def ask(conn: Conn, claim_id: UUID, user: User, question: str, *, per_day: int) -> UUID:
    question_id = uuid4()
    async with conn.transaction():
        # Two questions of one person at the same moment are counted one after the other.
        await conn.execute("select 1 from users where id = %s for no key update", (user.id,))
        if await asked_lately(conn, user.id) >= per_day:
            raise NotAskableError(f"You can ask {per_day} questions in 24 hours. Try again later.")
        await _check_claim(conn, claim_id)
        cursor = await conn.execute(
            "insert into questions (id, claim_id, asked_by, question) values (%s, %s, %s, %s)"
            " on conflict (claim_id) where answered_at is null do nothing returning id",
            (question_id, claim_id, user.id, question),
        )
        if await cursor.fetchone() is None:
            raise NotAskableError("The question before this one is still being answered.")
        payload = {"question_id": str(question_id)}
        await enqueue(
            conn, ANSWER_QUESTION, {**payload, "claim_id": str(claim_id)}, max_attempts=ATTEMPTS
        )
        await append_event(
            conn, actor=user.actor, event_type="question_asked", claim_id=claim_id, payload=payload
        )
    return question_id


async def _check_claim(conn: Conn, claim_id: UUID) -> None:
    cursor = await conn.execute(
        "select status, draft_decision is not null as drafted, (select count(*) from pages p"
        " where p.claim_id = c.id and p.duplicate_of is null) as pages from claims c where id = %s",
        (claim_id,),
    )
    claim = await cursor.fetchone()
    if claim is None or not claim["drafted"]:
        raise NotAskableError("There is nothing to ask about until the claim has its draft.")
    if claim["status"] == "deleted":
        raise NotAskableError("This claim was deleted. Restore it to ask about it.")
    if claim["pages"] > MOST_PAGES:
        raise NotAskableError(f"The chat reads claims of up to {MOST_PAGES} pages.")


async def asked_lately(conn: Conn, user_id: UUID) -> int:
    cursor = await conn.execute(
        "select count(*) as asked from questions"
        " where asked_by = %s and asked_at > now() - interval '24 hours'",
        (user_id,),
    )
    row = await cursor.fetchone()
    assert row is not None, "a count is always one row"
    return int(row["asked"])


async def claim_questions(conn: Conn, claim_id: UUID) -> list[dict[str, Any]]:
    """All that was asked about a claim, in order. An answer is outdated when the draft has been
    worked out again since."""
    cursor = await conn.execute(
        "select q.id, u.name as asked_by, q.asked_at, q.question, q.steps, q.so_far, q.answer,"
        " q.answered_at is null as waiting, q.answer is not null"
        "   and q.adjudication_id is distinct from c.adjudication_id as outdated"
        " from questions q join users u on u.id = q.asked_by join claims c on c.id = q.claim_id"
        " where q.claim_id = %s order by q.asked_at, q.id",
        (claim_id,),
    )
    return await cursor.fetchall()


async def get_question(conn: Conn, question_id: UUID) -> Asked | None:
    cursor = await conn.execute(
        "select id, claim_id, question, asked_at, answered_at is not null as closed"
        " from questions where id = %s",
        (question_id,),
    )
    row = await cursor.fetchone()
    return Asked(**row) if row else None


async def earlier_exchanges(conn: Conn, asked: Asked) -> list[Exchange]:
    cursor = await conn.execute(
        "select question, answer from questions"
        " where claim_id = %s and asked_at < %s and answer is not null"
        " order by asked_at desc limit %s",
        (asked.claim_id, asked.asked_at, REMEMBERED),
    )
    return [
        Exchange(row["question"], tuple(s["text"] for s in row["answer"]["statements"]))
        for row in reversed(await cursor.fetchall())
    ]


async def save_progress(
    conn: Conn, asked: Asked, steps: Iterable[Step], so_far: Iterable[Statement]
) -> None:
    """What an officer sees while the answer is written. Nothing of it changes a closed question."""
    await conn.execute(
        "update questions set steps = %s, so_far = %s where id = %s and answered_at is null",
        (Jsonb([asdict(step) for step in steps]), Jsonb(_statements_json(so_far)), asked.id),
    )


async def save_answer(
    conn: Conn, asked: Asked, answer: Answer, proposal: Proposal, adjudication_id: UUID | None
) -> None:
    said = {
        "model": proposal.model, "prompt_version": proposal.prompt_version,
        "verdict": answer.verdict.value, "shown": len(answer.statements),
        "left_out": answer.left_out,
    }  # fmt: skip
    async with conn.transaction():
        cursor = await conn.execute(
            "update questions set answer = %s, so_far = default, adjudication_id = %s,"
            " model = %s, prompt_version = %s, answered_at = now()"
            " where id = %s and answered_at is null returning id",
            (Jsonb(_answer_json(answer)), adjudication_id, proposal.model, proposal.prompt_version,
             asked.id),
        )  # fmt: skip
        if await cursor.fetchone() is not None:  # else an earlier attempt has saved one
            await _tell(conn, asked, "question_answered", said)


async def give_up(conn: Conn, asked: Asked) -> None:
    """No model gave an answer: the question is closed, and the officer may ask again."""
    async with conn.transaction():
        cursor = await conn.execute(
            "update questions set so_far = default, answered_at = now()"
            " where id = %s and answered_at is null returning id",
            (asked.id,),
        )
        if await cursor.fetchone() is not None:
            await _tell(conn, asked, "question_unanswered", {})


async def _tell(conn: Conn, asked: Asked, event_type: str, said: dict[str, Any]) -> None:
    await append_event(
        conn, actor="system:worker", event_type=event_type, claim_id=asked.claim_id,
        payload={"question_id": str(asked.id), **said},
    )  # fmt: skip


def _answer_json(answer: Answer) -> dict[str, Any]:
    return {
        "verdict": answer.verdict.value,
        "statements": _statements_json(answer.statements),
        "leaves": [asdict(part) for part in answer.leaves],
        "clauses": [clause.label for clause in answer.clauses],
        "left_out": answer.left_out,
        "look_at": list(answer.look_at),
    }


def _statements_json(statements: Iterable[Statement]) -> list[dict[str, Any]]:
    return [
        {"text": statement.text, "quotes": [_quote_json(quote) for quote in statement.quotes]}
        for statement in statements
    ]


def _quote_json(quote: Quote) -> dict[str, Any]:
    source = quote.source
    said = {"words": quote.words, "compare": quote.standing is Standing.COMPARE}
    if isinstance(source, Page):
        box = vars(quote.box) if quote.box else None
        return {**said, "clause_id": None, "page": {"page_id": source.page_id, "box": box}}
    clause = source.label if source.kind is PassageKind.CLAUSE else None
    return {**said, "clause_id": clause, "page": None}
