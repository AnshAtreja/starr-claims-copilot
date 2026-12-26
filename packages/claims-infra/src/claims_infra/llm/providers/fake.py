"""A scripted provider for tests and offline runs: no network, no keys, fully deterministic."""

from collections import deque
from collections.abc import Iterable

from pydantic import BaseModel

from claims_infra.errors import ProviderError
from claims_infra.llm.types import LlmRequest, Reply, ReplyListener


class FakeProvider:
    """Returns or raises its scripted steps in order, and records every call it receives."""

    def __init__(
        self,
        name: str,
        region: str,
        script: Iterable[Reply | ProviderError] = (),
        *,
        models: Iterable[str] = (),
    ) -> None:
        self._name = name
        self._region = region
        self._script: deque[Reply | ProviderError] = deque(script)
        self._models = frozenset(models)
        self.calls: list[tuple[str, LlmRequest]] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def region(self) -> str:
        return self._region

    async def generate(
        self,
        model: str,
        request: LlmRequest,
        output_type: type[BaseModel],
        listener: ReplyListener | None = None,
    ) -> Reply:
        self.calls.append((model, request))
        if not self._script:
            raise ProviderError(f"{self._name}: no scripted reply left", retryable=False)
        step = self._script.popleft()
        if isinstance(step, ProviderError):
            raise step
        if listener:  # one character after the other: a listener has to cope with any cut
            for end in range(1, len(step.json_text) + 1):
                await listener(step.json_text[:end])
        return step

    async def list_models(self) -> frozenset[str]:
        return self._models
