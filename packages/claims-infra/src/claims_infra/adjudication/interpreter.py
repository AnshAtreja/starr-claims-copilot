"""Answers a clause question about a claim's treatment (implements claims_core ClauseInterpreter).

Asked only when the wording table cannot settle the question and the answer can change the
outcome (claims_core.screening). claims_core.citations checks the quote and the item named.
"""

from claims_core.adjudication import Question, Treatment
from claims_core.citations import AnswerProposal, expected_clause
from claims_core.policy import Ruleset
from claims_infra.adjudication import prompts
from claims_infra.adjudication.schemas import ClauseReading
from claims_infra.llm.gateway import LlmGateway
from claims_infra.llm.types import Effort, LlmRequest, LlmTask, TextPart


class LlmClauseInterpreter:
    def __init__(self, gateway: LlmGateway) -> None:
        self._gateway = gateway

    async def interpret(
        self, question: Question, treatment: Treatment, ruleset: Ruleset
    ) -> AnswerProposal:
        clause = expected_clause(question, ruleset)
        request = LlmRequest(
            task=LlmTask.INTERPRET_CLAUSE,
            prompt_version=prompts.INTERPRET_VERSION,
            instructions=prompts.interpret_instructions(question, clause, ruleset),
            parts=(TextPart(prompts.treatment_data(treatment, question)),),
            max_output_tokens=2048,
            effort=Effort.MEDIUM,
        )
        reading = (await self._gateway.run(request, ClauseReading)).output
        return AnswerProposal(
            reading.applies, reading.item, reading.clause_id, reading.quote, reading.confidence
        )
