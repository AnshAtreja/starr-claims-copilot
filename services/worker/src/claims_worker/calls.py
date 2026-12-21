"""Model-call records per claim. The gateway is shared by all claims a worker processes at once,
so each call is filed under the claim whose task made it (a context variable set per job)."""

from collections import defaultdict
from contextvars import ContextVar
from uuid import UUID

from claims_infra.llm.gateway import LlmCall

current_claim: ContextVar[UUID | None] = ContextVar("current_claim", default=None)


class ClaimCallSink:
    def __init__(self) -> None:
        self._calls: defaultdict[UUID | None, list[LlmCall]] = defaultdict(list)

    def record(self, call: LlmCall) -> None:
        self._calls[current_claim.get()].append(call)

    def take(self, claim_id: UUID) -> list[LlmCall]:
        """The claim's calls so far, removed from the sink (the worker writes them to llm_calls)."""
        return self._calls.pop(claim_id, [])
