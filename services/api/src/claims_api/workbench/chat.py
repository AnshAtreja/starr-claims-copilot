"""Asking about one claim (ADR-0016). The API takes the question and shows what came of it. The
worker answers, because only the worker can reach a model, and claims_core.chat decides what may be
shown."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from claims_api.runtime import Runtime, RuntimeDep
from claims_api.workbench.auth import CurrentUser
from claims_api.workbench.claim_dto import FromRow, Source
from claims_core.chat.answer import Verdict
from claims_core.chat.parts import Why
from claims_core.chat.steps import StepKind
from claims_infra.db.claims_repo import get_claim
from claims_infra.db.questions_repo import ask, asked_lately, claim_questions
from claims_infra.errors import NotAskableError

log = structlog.get_logger()


class NewQuestion(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Asked(BaseModel):
    id: UUID


class QuoteShown(BaseModel):
    """Words that code found in their source: a page, a clause, or else the working."""

    words: str
    compare: bool  # OCR cannot confirm them on the page, so the officer has to look
    page: Source | None
    clause_id: str | None


class StatementShown(BaseModel):
    text: str
    quotes: list[QuoteShown]


class OpenPartShown(BaseModel):
    """A part of the question that no statement answers."""

    words: str  # as they stand in the question; empty: which part is not known
    why: Why


class AnswerShown(BaseModel):
    verdict: Verdict
    statements: list[StatementShown]
    leaves: list[OpenPartShown] = []  # answers from before 26 Dec 2026 have none
    clauses: list[str]  # those that the quoted working names, to be read with it
    left_out: int  # statements whose quotes or numbers were not found in the claim
    look_at: list[UUID]  # the pages those named


class StepShown(BaseModel):
    """Something the copilot did for an answer. `found` without a page or a clause: in the
    working."""

    kind: StepKind
    pages: int | None
    page_id: UUID | None
    clause_id: str | None


class QuestionAsked(FromRow):
    id: UUID
    asked_by: str
    asked_at: datetime
    question: str
    waiting: bool
    steps: list[StepShown]
    so_far: list[StatementShown]  # while it is waiting: what is proven already
    answer: AnswerShown | None  # null while it is waiting, and when no model gave one
    outdated: bool  # the draft has been worked out again since


class ClaimChat(BaseModel):
    open: bool  # false: the models or the chat are switched off
    left: int  # questions this person may still ask in 24 hours
    questions: list[QuestionAsked]


router = APIRouter(prefix="/api/claims/{claim_id}/questions", tags=["chat"])


@router.get("")
async def questions(claim_id: UUID, runtime: RuntimeDep, user: CurrentUser) -> ClaimChat:
    async with runtime.pool.connection() as conn:
        if await get_claim(conn, claim_id) is None:
            raise HTTPException(404, "There is no such claim")
        rows = await claim_questions(conn, claim_id)
        asked = await asked_lately(conn, user.id)
    return ClaimChat(
        open=_is_open(runtime),
        left=max(runtime.settings.chat_questions_per_day - asked, 0),
        questions=[QuestionAsked.model_validate(row) for row in rows],
    )


@router.post("", status_code=201)
async def ask_question(
    claim_id: UUID, body: NewQuestion, runtime: RuntimeDep, user: CurrentUser
) -> Asked:
    if not _is_open(runtime):
        raise HTTPException(409, "The chat is switched off.")
    per_day = runtime.settings.chat_questions_per_day
    async with runtime.pool.connection() as conn:
        try:
            question_id = await ask(conn, claim_id, user, body.question, per_day=per_day)
        except NotAskableError as exc:
            raise HTTPException(409, str(exc)) from exc
    log.info("question_asked", claim_id=str(claim_id), question_id=str(question_id))
    return Asked(id=question_id)


def _is_open(runtime: Runtime) -> bool:
    return runtime.settings.extract_with_model and runtime.settings.chat_questions_per_day > 0
