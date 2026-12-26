"""Questions about a claim: one at a time, a number a day, on record without their words."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from claims_core.chat.answer import Answer, Exchange, Proposal, Statement, Verdict
from claims_core.chat.parts import OpenPart, Why
from claims_core.chat.quotes import Quote, Standing
from claims_core.chat.sources import MOST_PAGES, Page, Passage, PassageKind
from claims_core.chat.steps import Step, StepKind
from claims_core.contract import Decision, DocType
from claims_core.decision import Outcome
from claims_core.ocr import Box, OcrPage
from claims_core.review import Role
from claims_infra.db.audit import claim_events, verify_chain
from claims_infra.db.claims_repo import NewClaim, NewFile, create_claim, get_files, save_outcome
from claims_infra.db.pages_repo import NewPage, insert_pages
from claims_infra.db.pool import Pool
from claims_infra.db.questions_repo import (
    ANSWER_QUESTION,
    ask,
    asked_lately,
    claim_questions,
    earlier_exchanges,
    get_question,
    give_up,
    save_answer,
    save_progress,
)
from claims_infra.db.users_repo import User, add_user, find_user
from claims_infra.errors import NotAskableError
from claims_infra.queue import JobQueue

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

PAGE = Page("P1", "page-1", DocType.BILL, OcrPage(10, 10, (), "test"))
CLAUSE = Passage("4.1", PassageKind.CLAUSE, "Room rent limit.")
WORKING = Passage("W1", PassageKind.WORKING, "Length of stay: 6 days.")
STATEMENT = Statement(
    "The room is limited.",
    (Quote(PAGE, "Room rent", Standing.COMPARE, Box(1, 2, 3, 4)), Quote(CLAUSE, "Room rent limit."),
     Quote(WORKING, "Length of stay: 6 days.")),
)  # fmt: skip
LEAVES = (OpenPart("not all of it", Why.NOT_FOUND),)
ANSWER = Answer(Verdict.PARTLY, (STATEMENT,), (CLAUSE,), 1, ("page-1",), LEAVES)
PROPOSAL = Proposal(Verdict.ANSWERED, (), "fake:model", "chat-v1")


async def person(conn: Any, username: str = "asha") -> User:
    await add_user(conn, username, username.title(), Role.OFFICER, "password", actor="test")
    found = await find_user(conn, username)
    assert found is not None
    return found[0]


async def claim(conn: Any, *, pages: int = 1, drafted: bool = True) -> UUID:
    new = NewClaim("CLM-T1", "STH1", "seed", None, str(uuid4()), [NewFile("scan.pdf")])
    claim_id, _ = await create_claim(conn, new)
    (file,) = await get_files(conn, claim_id)
    scans = [NewPage(file.id, n, f"scan.pdf#{n}", "images/x", 10, 10, "x") for n in range(pages)]
    await insert_pages(conn, claim_id, scans)
    if drafted:
        await save_outcome(
            conn, claim_id, facts={"fields": {}}, adjudication_id=None, network=(None, None),
            result={"decision": "query", "payable_amount": 0, "fraud_flags": []},
            draft=Outcome(Decision.QUERY, Decimal(0), ("no plan",), ()),
        )  # fmt: skip
    return claim_id


async def answered(conn: Any, question_id: UUID) -> None:
    asked = await get_question(conn, question_id)
    assert asked is not None
    await save_answer(conn, asked, ANSWER, PROPOSAL, None)


def test_a_question_goes_to_the_worker_and_is_answered_once(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                asha, claim_id = await person(conn), await claim(conn)
                question_id = await ask(conn, claim_id, asha, "Why not all of it?", per_day=5)
                (row,) = await claim_questions(conn, claim_id)
                assert (row["asked_by"], row["question"]) == ("Asha", "Why not all of it?")
                assert (row["waiting"], row["answer"], row["outdated"]) == (True, None, False)
            job = await JobQueue(pool, [ANSWER_QUESTION], owner="test").lease()
            assert job is not None
            assert job.payload == {"question_id": str(question_id), "claim_id": str(claim_id)}

        async with db() as pool, pool.connection() as conn:
            await answered(conn, question_id)
            await answered(conn, question_id)  # delivered twice
            (row,) = await claim_questions(conn, claim_id)
            assert (row["waiting"], row["outdated"]) == (False, False)
            assert row["answer"]["clauses"] == ["4.1"]
            assert row["answer"]["leaves"] == [{"words": "not all of it", "why": "not_found"}]
            assert row["answer"]["statements"][0]["quotes"] == [
                {"words": "Room rent", "compare": True, "clause_id": None,
                 "page": {"page_id": "page-1", "box": {"x0": 1, "y0": 2, "x1": 3, "y1": 4}}},
                {"words": "Room rent limit.", "compare": False, "clause_id": "4.1", "page": None},
                {"words": "Length of stay: 6 days.", "compare": False, "clause_id": None,
                 "page": None},
            ]  # fmt: skip
            events = [e for e in await claim_events(conn, claim_id) if "question" in e.event_type]
            assert [(e.actor, e.event_type) for e in events] == [
                ("Asha", "question_asked"), ("system:worker", "question_answered"),
            ]  # fmt: skip
            assert events[1].payload == {
                "question_id": str(question_id), "model": "fake:model", "prompt_version": "chat-v1",
                "verdict": "partly", "shown": 1, "left_out": 1,
            }  # fmt: skip
            assert await verify_chain(conn) is None

    asyncio.run(scenario())


def test_when_a_question_is_refused_the_officer_is_told_why(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, kiran = await person(conn), await person(conn, "kiran")
            for unready in (uuid4(), await claim(conn, drafted=False)):
                with pytest.raises(NotAskableError, match="until the claim has its draft"):
                    await ask(conn, unready, asha, "Why?", per_day=5)
            with pytest.raises(NotAskableError, match="up to 40 pages"):
                await ask(conn, await claim(conn, pages=MOST_PAGES + 1), asha, "Why?", per_day=5)

            claim_id = await claim(conn, pages=MOST_PAGES)
            first = await ask(conn, claim_id, asha, "Why?", per_day=1)
            with pytest.raises(NotAskableError, match="still being answered"):
                await ask(conn, claim_id, kiran, "And the room?", per_day=1)
            await answered(conn, first)
            with pytest.raises(NotAskableError, match="1 questions in 24 hours"):
                await ask(conn, claim_id, asha, "And the room?", per_day=1)
            await ask(conn, claim_id, kiran, "And the room?", per_day=1)  # each has a number

            await conn.execute("update questions set asked_at = asked_at - interval '1 day'")
            assert await asked_lately(conn, asha.id) == 0
            row = await (await conn.execute(
                "select count(*) as n from audit_events where event_type = 'question_asked'"
            )).fetchone()  # fmt: skip
            assert row == {"n": 2}  # a refused question leaves nothing behind

    asyncio.run(scenario())


def test_two_questions_at_the_same_moment_are_counted_one_after_the_other(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                asha, claims = await person(conn), [await claim(conn) for _ in range(3)]

            async def send(claim_id: UUID) -> bool:
                async with pool.connection() as conn:
                    try:
                        await ask(conn, claim_id, asha, "Why?", per_day=1)
                    except NotAskableError:
                        return False
                    return True

            assert sorted(await asyncio.gather(*map(send, claims))) == [False, False, True]

    asyncio.run(scenario())


def test_a_question_no_model_could_answer_is_closed_and_can_be_asked_again(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, claim_id = await person(conn), await claim(conn)
            asked = await get_question(conn, await ask(conn, claim_id, asha, "Why?", per_day=5))
            assert asked is not None
            await give_up(conn, asked)
            await give_up(conn, asked)
            (row,) = await claim_questions(conn, claim_id)
            assert (row["waiting"], row["answer"], row["outdated"]) == (False, None, False)
            await answered(conn, asked.id)  # too late: the officer has been told
            (row,) = await claim_questions(conn, claim_id)
            assert row["answer"] is None
            again = await ask(conn, claim_id, asha, "Why?", per_day=5)
            assert again != asked.id
            events = [e.event_type for e in await claim_events(conn, claim_id)]
            assert events[-3:] == ["question_asked", "question_unanswered", "question_asked"]

    asyncio.run(scenario())


def test_an_answer_can_be_followed_while_it_is_written(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, claim_id = await person(conn), await claim(conn)
            asked = await get_question(conn, await ask(conn, claim_id, asha, "Why?", per_day=5))
            assert asked is not None
            steps = [Step(StepKind.OPENED, pages=1), Step(StepKind.FOUND, page_id="page-1")]
            await save_progress(conn, asked, steps, [STATEMENT])
            (row,) = await claim_questions(conn, claim_id)
            assert (row["waiting"], row["answer"]) == (True, None)
            assert [s["text"] for s in row["so_far"]] == ["The room is limited."]
            opened, found = row["steps"]
            assert opened == {"kind": "opened", "pages": 1, "page_id": None, "clause_id": None}
            assert (found["kind"], found["page_id"]) == ("found", "page-1")

            await answered(conn, asked.id)
            await save_progress(conn, asked, [], [])  # late, from an attempt that was given up
            (row,) = await claim_questions(conn, claim_id)
            assert (row["waiting"], row["steps"], row["so_far"]) == (False, [opened, found], [])

    asyncio.run(scenario())


def test_the_last_five_questions_go_along_with_a_new_one(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                asha, claim_id = await person(conn), await claim(conn)
                other = await ask(conn, await claim(conn), asha, "Another claim?", per_day=50)
                await answered(conn, other)
            for n in range(7):  # each in a transaction of its own, as they come
                async with pool.connection() as conn:
                    question_id = await ask(conn, claim_id, asha, f"Question {n}", per_day=50)
                    asked = await get_question(conn, question_id)
                    assert asked is not None
                    if n != 6:
                        await (give_up(conn, asked) if n == 3 else answered(conn, question_id))
            async with pool.connection() as conn:
                assert await earlier_exchanges(conn, asked) == [
                    Exchange(f"Question {n}", ("The room is limited.",)) for n in (0, 1, 2, 4, 5)
                ]

    asyncio.run(scenario())
