"""Asks a model an officer's question about one claim (implements claims_core ClaimChat).

The model sees pictures of the pages, not OCR's text of them: OCR is the second reader that the
quotes are checked against, and a check against the text the model was given would prove nothing.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence

from claims_core.chat.answer import Exchange, Proposal, ProposedStatement, Verdict
from claims_core.chat.parts import OpenPart, Why
from claims_core.chat.sources import ClaimSources
from claims_core.ports import AnswerListener
from claims_infra.chat import prompts
from claims_infra.chat.schemas import ChatReply, Quote, Statement, finished_statements
from claims_infra.documents.render import to_jpeg
from claims_infra.llm.gateway import LlmGateway
from claims_infra.llm.types import ImagePart, LlmRequest, LlmTask, Part, TextPart


class LlmClaimChat:
    def __init__(self, gateway: LlmGateway) -> None:
        self._gateway = gateway

    async def answer(
        self,
        question: str,
        sources: ClaimSources,
        picture: Callable[[str], Awaitable[bytes]],
        earlier: Sequence[Exchange] = (),
        listener: AnswerListener | None = None,
    ) -> Proposal:
        parts: list[Part] = []
        for page in sources.pages:  # one at a time: the stored picture is large, the JPEG is not
            image = await asyncio.to_thread(to_jpeg, await picture(page.page_id))
            parts += [TextPart(prompts.page_heading(page)), ImagePart(image, "image/jpeg")]
        # The question comes last: what stands before it is the same for the next one, and a
        # provider that recognises the beginning of a request charges less for it.
        parts += [
            TextPart(prompts.working_data(sources)),
            TextPart(prompts.question_data(question, earlier)),
        ]
        request = LlmRequest(
            task=LlmTask.CHAT,
            prompt_version=prompts.CHAT_VERSION,
            instructions=prompts.chat_instructions(sources.clauses),
            parts=tuple(parts),
        )
        hears = _Statements(sources, listener) if listener else None
        result = await self._gateway.run(request, ChatReply, hears)
        reply = result.output
        statements = tuple(_proposed(statement, sources) for statement in reply.statements)
        leaves = tuple(OpenPart(part.words, Why(part.why)) for part in reply.leaves)
        return Proposal(
            Verdict(reply.verdict), statements, str(result.model), result.prompt_version, leaves
        )


class _Statements:
    """Hears the reply grow, and tells the listener of each statement once it is finished."""

    def __init__(self, sources: ClaimSources, listener: AnswerListener) -> None:
        self._sources = sources
        self._listener = listener
        self._told = 0

    async def __call__(self, reply: str) -> None:
        if not reply:
            self._told = 0
            await self._listener.begins()
        for statement in finished_statements(reply)[self._told :]:
            self._told += 1
            await self._listener.proposes(_proposed(statement, self._sources))


def _proposed(statement: Statement, sources: ClaimSources) -> ProposedStatement:
    quotes = tuple(_copied(quote, sources) for quote in statement.quotes)
    return ProposedStatement(statement.text, quotes)


def _copied(quote: Quote, sources: ClaimSources) -> tuple[str, str]:
    """The label of the source, and the words without the label we had put in front of them."""
    source = sources.find(quote.source)
    label = source.label if source else quote.source
    return label, prompts.without_label(label, quote.words)
