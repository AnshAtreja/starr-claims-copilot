import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest

from claims_infra.download import DownloadError
from claims_infra.errors import DocumentError, LlmConfigError, ProviderError, ResidencyError
from claims_infra.llm.gateway import LlmCall
from claims_worker.calls import ClaimCallSink, current_claim
from claims_worker.main import is_retryable


@pytest.mark.parametrize(
    ("error", "retryable"),
    [
        (DocumentError("corrupt PDF"), False),
        (LlmConfigError("unknown model"), False),
        (ResidencyError("region not allowed"), False),
        (DownloadError("HTTP 404", retryable=False), False),
        (DownloadError("HTTP 503", retryable=True), True),
        (ProviderError("HTTP 429", retryable=True), True),
        (ConnectionResetError(), True),
    ],
)
def test_only_failures_that_can_pass_next_time_are_retried(
    error: Exception, retryable: bool
) -> None:
    assert is_retryable(error) is retryable


def test_model_calls_are_filed_under_the_claim_that_made_them() -> None:
    sink = ClaimCallSink()
    first, second = uuid4(), uuid4()

    def call(task: str) -> LlmCall:
        return LlmCall(task, "fake:model", "in", "v1", "ok", Decimal("0.001"), 10)

    async def work(claim_id: object, task: str) -> None:
        current_claim.set(claim_id)  # type: ignore[arg-type]
        await asyncio.sleep(0)
        sink.record(call(task))

    async def both() -> None:
        await asyncio.gather(work(first, "a"), work(second, "b"), work(first, "c"))

    asyncio.run(both())
    assert [c.task for c in sink.take(first)] == ["a", "c"]
    assert [c.task for c in sink.take(second)] == ["b"]
    assert sink.take(first) == []
