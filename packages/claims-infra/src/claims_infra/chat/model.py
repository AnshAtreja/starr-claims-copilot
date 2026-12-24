"""Asks a model an officer's question about one claim (implements claims_core ClaimChat).

The model sees pictures of the pages, not OCR's text of them: OCR is the second reader that the
quotes are checked against, and a check against the text the model was given would prove nothing.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence

from claims_core.chat.answer import Exchange, Proposal, ProposedStatement, Verdict
from claims_core.chat.sources import ClaimSources
from claims_infra.chat import prompts
from claims_infra.chat.schemas import ChatReply, Quote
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
        result = await self._gateway.run(request, ChatReply)
        reply = result.output
        statements = tuple(
            ProposedStatement(s.text, tuple(_copied(quote, sources) for quote in s.quotes))
            for s in reply.statements
        )
        return Proposal(
            Verdict(reply.verdict), statements, str(result.model), result.prompt_version
        )


def _copied(quote: Quote, sources: ClaimSources) -> tuple[str, str]:
    """The label of the source, and the words without the label we had put in front of them."""
    source = sources.find(quote.source)
    label = source.label if source else quote.source
    return label, prompts.without_label(label, quote.words)
