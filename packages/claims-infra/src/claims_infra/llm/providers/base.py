"""The contract every provider adapter implements.

An adapter maps the neutral request onto its provider's API (images, schema-constrained JSON
output, reasoning effort), normalises token usage to `Usage`, reports why generation stopped, and
wraps every SDK and network failure in `ProviderError` with an honest `retryable` flag. Error
messages carry status codes and the provider's own error text, never claim content.
"""

from typing import Protocol

from pydantic import BaseModel

from claims_infra.llm.types import LlmRequest, Reply, ReplyListener


class LlmProvider(Protocol):
    """One API account at one provider, for example a Gemini API project."""

    @property
    def name(self) -> str:
        """The provider half of `provider:model`, for example `gemini`."""
        ...

    @property
    def region(self) -> str:
        """Where this account processes data (`in`, `global`, ...), as declared in settings."""
        ...

    async def generate(
        self,
        model: str,
        request: LlmRequest,
        output_type: type[BaseModel],
        listener: ReplyListener | None = None,
    ) -> Reply:
        """Call the model with output constrained to the schema. A listener hears the reply grow."""
        ...

    async def list_models(self) -> frozenset[str]:
        """The model ids this account can call: a free check that a route names real models."""
        ...
