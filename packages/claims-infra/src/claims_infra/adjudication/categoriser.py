"""Places bill lines the wording table does not know (implements claims_core LineCategoriser).

One call per claim carries every unplaced line. The answers are proposals: claims_core checks
each quote against the clause index before a category can change an amount.
"""

from collections.abc import Sequence

from claims_core.adjudication import BillLine
from claims_core.citations import LineProposal
from claims_core.policy import Ruleset
from claims_infra.adjudication import prompts
from claims_infra.adjudication.schemas import UNKNOWN, LinePlacements
from claims_infra.llm.gateway import LlmGateway
from claims_infra.llm.types import LlmRequest, LlmTask, TextPart

# An answer takes about 62 tokens a line. A reply that is cut off is useless and sends every line
# to an officer, so a line gets twice that, and the model's own reasoning some room.
REPLY_TOKENS, REPLY_TOKENS_PER_LINE = 1024, 128


class LlmLineCategoriser:
    def __init__(self, gateway: LlmGateway) -> None:
        self._gateway = gateway

    async def categorise(
        self, lines: Sequence[BillLine], ruleset: Ruleset
    ) -> list[LineProposal | None]:
        """One proposal per line, in order; None where the model gave none or said unknown."""
        if not lines:
            return []
        request = LlmRequest(
            task=LlmTask.CATEGORISE_LINES,
            prompt_version=prompts.CATEGORISE_VERSION,
            instructions=prompts.categorise_instructions(ruleset),
            parts=(TextPart(prompts.bill_lines_data([line.description for line in lines])),),
            max_output_tokens=REPLY_TOKENS + REPLY_TOKENS_PER_LINE * len(lines),
        )
        result = await self._gateway.run(request, LinePlacements)
        proposals: list[LineProposal | None] = [None] * len(lines)
        for answer in result.output.lines:
            index = answer.line - 1
            if not 0 <= index < len(lines) or answer.category == UNKNOWN:
                continue  # a line number it was not given, or no category: an officer decides
            proposals[index] = LineProposal(
                answer.category, answer.item, answer.clause_id, answer.quote, answer.confidence
            )
        return proposals
