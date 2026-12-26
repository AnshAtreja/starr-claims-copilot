"""Stage 10: price every bill line under the plan's ruleset and decide the claim (ARCHITECTURE 7).

Models are asked only what the wording table cannot settle: unfamiliar bill lines, and clause
questions that can change the outcome. Their answers are proposals that claims_core verifies.
A model that is unavailable sends the line or question to an officer; it never blocks a claim.
"""

from collections.abc import Sequence
from dataclasses import replace

from claims_core.adjudication import (
    BillLine,
    ClaimInput,
    ClauseAnswer,
    PricedLine,
    Question,
    Treatment,
)
from claims_core.citations import (
    AnswerProposal,
    LineProposal,
    price_by_table,
    verify_answer,
    verify_line,
)
from claims_core.decision import decide, undecided
from claims_core.engine import adjudicate
from claims_core.inputs import bill_lines, says_day_care, stay, treatment
from claims_core.policy import Ruleset
from claims_core.screening import Screening, screen
from claims_core.unanswered import NO_ANSWER, NOT_SET_UP
from claims_infra.errors import LlmUnavailableError
from claims_worker.context import ClaimRun, Deps, StageContext, StageResult

NO_PLAN = "The plan could not be read from the documents"
NOT_LISTED = "our word list does not have it"


async def run(ctx: StageContext) -> StageResult:
    claim, deps = ctx.claim, ctx.deps
    assert claim.facts is not None, "resolve runs before adjudicate"
    assert claim.member is not None, "member runs before adjudicate"
    admitted = stay(claim.facts)
    plan = claim.member.plan
    ruleset = deps.rulebook.ruleset(plan, admitted.rules_on or claim.received_on) if plan else None
    if ruleset is None:
        reason = f"No ruleset for plan {plan} on the admission date" if plan else NO_PLAN
        claim.claim_input, claim.adjudication = None, None
        claim.outcome = undecided(reason, claim.facts.problems, claim.signals)
        return StageResult("adjudicate", "query: no ruleset")
    lines = await _price(claim, bill_lines(claim.facts), ruleset, deps)
    cared = treatment(claim.facts)
    screening = screen(cared, claim.member, admitted, ruleset, deps.rulebook.terms)
    answers = {**screening.answers, **await _ask(claim, screening, cared, ruleset, deps)}
    inputs = ClaimInput(
        ruleset, deps.rulebook.terms, claim.member, admitted, cared, lines, answers,
        says_day_care=says_day_care(claim.facts), network=await _network(claim, cared, deps),
        problems=claim.facts.problems, signals=claim.signals,
    )  # fmt: skip
    claim.claim_input, claim.adjudication = inputs, adjudicate(inputs)
    claim.outcome = decide(claim.adjudication, inputs)
    calls = sum(claim.model_calls.values())
    detail = f"{claim.outcome.decision.value} under {ruleset.version}, {len(lines)} line(s)"
    return StageResult("adjudicate", f"{detail}, {calls} model call(s)")


async def _network(claim: ClaimRun, cared: Treatment, deps: Deps) -> bool | None:
    """As the request or an officer said for this claim; else as is known about its hospital."""
    if claim.network is None and cared.hospital and deps.hospitals is not None:
        claim.network = await deps.hospitals.in_network(cared.hospital)
        claim.network_from = None if claim.network is None else "hospital"
    return claim.network


async def _price(
    claim: ClaimRun, lines: Sequence[BillLine], ruleset: Ruleset, deps: Deps
) -> tuple[PricedLine, ...]:
    """The wording table first; the model only for the lines it does not know."""
    table = [price_by_table(line, deps.rulebook.terms, ruleset) for line in lines]
    unplaced = [line for line, priced in zip(lines, table, strict=True) if priced is None]
    proposals, note = await _categorise(claim, unplaced, ruleset, deps)
    checked = iter(
        _with_note(verify_line(line, proposal, ruleset), note)
        for line, proposal in zip(unplaced, proposals, strict=True)
    )
    return tuple(priced if priced is not None else next(checked) for priced in table)


async def _categorise(
    claim: ClaimRun, unplaced: list[BillLine], ruleset: Ruleset, deps: Deps
) -> tuple[Sequence[LineProposal | None], str]:
    """The model's proposals for the unplaced lines, and a note for any line left without one."""
    none: list[LineProposal | None] = [None] * len(unplaced)
    if not unplaced:
        return none, ""
    if deps.categoriser is None:
        return none, f"{NOT_LISTED}, and {NOT_SET_UP}"
    _count(claim, "categorise_lines")
    try:
        return await deps.categoriser.categorise(unplaced, ruleset), ""
    except LlmUnavailableError:
        return none, f"{NOT_LISTED}, and {NO_ANSWER}"


async def _ask(
    claim: ClaimRun, screening: Screening, cared: Treatment, ruleset: Ruleset, deps: Deps
) -> dict[Question, ClauseAnswer]:
    answers: dict[Question, ClauseAnswer] = {}
    for question in screening.to_ask:
        proposal: AnswerProposal | None = None
        if deps.interpreter is not None:
            _count(claim, "interpret_clause")
            try:
                proposal = await deps.interpreter.interpret(question, cared, ruleset)
            except LlmUnavailableError:
                proposal = None
        answer = verify_answer(question, proposal, ruleset)
        if deps.interpreter is None:
            answer = replace(answer, note=NOT_SET_UP)
        hint = screening.hints.get(question)
        if answer.applies is None and answer.item is None and hint:
            answer = replace(answer, item=hint)  # the officer sees what the table spotted
        answers[question] = answer
    return answers


def _count(claim: ClaimRun, task: str) -> None:
    claim.model_calls[task] = claim.model_calls.get(task, 0) + 1


def _with_note(priced: PricedLine, note: str) -> PricedLine:
    return replace(priced, note=note) if note and priced.category is None else priced
