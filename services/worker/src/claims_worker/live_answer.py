"""What an officer sees of an answer while a model is writing it (ADR-0021).

Each sentence goes through the same check as the whole answer does at the end, and is shown when it
has passed. So nothing unproven is on the screen, not even for a moment.
"""

from claims_core.chat.answer import ProposedStatement, Statement, check
from claims_core.chat.sources import ClaimSources
from claims_core.chat.steps import Step, StepKind, found
from claims_infra.db.pool import Pool
from claims_infra.db.questions_repo import Asked, save_progress


class LiveAnswer:
    """Implements claims_core AnswerListener for one question."""

    def __init__(self, pool: Pool, asked: Asked, sources: ClaimSources) -> None:
        self._pool = pool
        self._asked = asked
        self._sources = sources
        self._steps = [Step(StepKind.OPENED, pages=len(sources.pages))]
        self._shown: list[Statement] = []

    async def begins(self) -> None:
        is_first = len(self._steps) == 1
        self._shown = []  # what the model before it had written goes with it
        await self._save(Step(StepKind.ASKED if is_first else StepKind.NEXT_MODEL))

    async def proposes(self, proposed: ProposedStatement) -> None:
        statement = check(proposed, self._sources)
        if statement is None:
            await self._save(Step(StepKind.LEFT_OUT))
        else:
            self._shown.append(statement)
            await self._save(*found(statement))

    async def _save(self, *steps: Step) -> None:
        self._steps = list(dict.fromkeys([*self._steps, *steps]))  # each place is named once
        async with self._pool.connection() as conn:
            await save_progress(conn, self._asked, self._steps, self._shown)
