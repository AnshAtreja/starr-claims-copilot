"""What the gateway guarantees, whichever provider answers: routing by configuration, fallbacks,
schema validation, the record/replay cache, cost records, and startup checks for residency and
prices. Everything runs against scripted fake providers: no network, no keys."""

import asyncio
from decimal import Decimal
from typing import Literal

import pytest
from pydantic import BaseModel

from claims_infra.errors import (
    CacheMissError,
    LlmConfigError,
    LlmUnavailableError,
    ProviderError,
    ResidencyError,
)
from claims_infra.llm.cache import InMemoryReplyCache
from claims_infra.llm.gateway import LlmCall, LlmGateway
from claims_infra.llm.pricing import Price, PriceTable
from claims_infra.llm.providers.fake import FakeProvider
from claims_infra.llm.residency import ResidencyGuard
from claims_infra.llm.routing import Route, RouteTable
from claims_infra.llm.types import (
    ImagePart,
    LlmRequest,
    LlmTask,
    Reply,
    ReplyListener,
    StopReason,
    Usage,
)
from claims_infra.settings import LlmCacheMode


class PageType(BaseModel):
    doc_type: Literal["bill", "discharge_summary", "prescription", "id_card", "lab_report", "other"]


PRICES = PriceTable(
    version="test",
    prices={
        "primary:reader": Price(Decimal("1"), Decimal("0.1"), Decimal("2")),
        "backup:reader": Price(Decimal("3"), Decimal("0.3"), Decimal("6")),
    },
)
BOTH = "primary:reader,backup:reader"
REQUEST = LlmRequest(
    task=LlmTask.CLASSIFY_PAGE,
    prompt_version="classify-v1",
    instructions="Classify the page.",
    parts=(ImagePart(data=b"CLM003 page 1", media_type="image/png"),),
)


def reply(doc_type: str = "bill", stop: StopReason = "end") -> Reply:
    return Reply(
        json_text=f'{{"doc_type": "{doc_type}"}}',
        usage=Usage(input_tokens=1_000, output_tokens=10),
        stop=stop,
    )


class Ticks:
    """A clock that moves on 250 ms every time it is read."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 0.25
        return self.now


class Calls:
    """Collects call records, as the llm_calls table does in the worker."""

    def __init__(self) -> None:
        self.records: list[LlmCall] = []

    def record(self, call: LlmCall) -> None:
        self.records.append(call)


def gateway(
    *providers: FakeProvider,
    route: str = "primary:reader",
    mode: LlmCacheMode = LlmCacheMode.READ_WRITE,
    allowed: frozenset[str] = frozenset({"global"}),
    sink: Calls | None = None,
    timeout_s: float = 120.0,
) -> LlmGateway:
    return LlmGateway(
        routes=RouteTable(routes={task: Route.parse(route) for task in LlmTask}),
        providers={provider.name: provider for provider in providers},
        prices=PRICES,
        guard=ResidencyGuard(allowed),
        cache=InMemoryReplyCache(),
        cache_mode=mode,
        sink=sink,
        timeout_s=timeout_s,
        clock=Ticks(),
    )


def test_a_task_is_answered_by_its_configured_model_and_costed() -> None:
    primary = FakeProvider("primary", "global", [reply()])
    result = asyncio.run(gateway(primary).run(REQUEST, PageType))
    assert result.output.doc_type == "bill"
    assert (str(result.model), result.region, result.cache_hit) == (
        "primary:reader",
        "global",
        False,
    )
    # 1,000 input tokens x $1 + 10 output tokens x $2, per million tokens
    assert result.cost_usd == Decimal("0.00102")
    assert result.latency_ms == 250


def test_switching_the_route_switches_the_provider_without_code_changes() -> None:
    primary = FakeProvider("primary", "global", [reply()])
    backup = FakeProvider("backup", "global", [reply()])
    asyncio.run(gateway(primary, backup, route="backup:reader").run(REQUEST, PageType))
    assert primary.calls == []
    assert [model for model, _ in backup.calls] == ["reader"]


def test_falls_back_to_the_next_model_when_a_provider_fails() -> None:
    primary = FakeProvider("primary", "global", [ProviderError("rate limited", retryable=True)])
    backup = FakeProvider("backup", "global", [reply("discharge_summary")])
    result = asyncio.run(gateway(primary, backup, route=BOTH).run(REQUEST, PageType))
    assert (result.model.provider, result.output.doc_type) == ("backup", "discharge_summary")


def test_a_reply_outside_the_schema_is_never_used_but_its_cost_is_recorded() -> None:
    primary = FakeProvider("primary", "global", [reply("invoice")])  # not a document type
    backup = FakeProvider("backup", "global", [reply("bill")])
    calls = Calls()
    result = asyncio.run(gateway(primary, backup, route=BOTH, sink=calls).run(REQUEST, PageType))
    assert result.model.provider == "backup"
    assert [(call.model, call.outcome) for call in calls.records] == [
        ("primary:reader", "invalid_output"),
        ("backup:reader", "ok"),
    ]
    assert calls.records[0].cost_usd == Decimal("0.00102")


def test_when_every_model_fails_the_error_says_whether_a_retry_can_help() -> None:
    primary = FakeProvider("primary", "global", [ProviderError("timeout", retryable=True)])
    backup = FakeProvider("backup", "global", [ProviderError("bad request", retryable=False)])
    with pytest.raises(LlmUnavailableError, match=r"timeout.*bad request") as caught:
        asyncio.run(gateway(primary, backup, route=BOTH).run(REQUEST, PageType))
    assert caught.value.retryable


def test_a_repeated_call_is_replayed_from_the_cache_with_its_recorded_cost() -> None:
    primary = FakeProvider("primary", "global", [reply()])
    llm = gateway(primary)
    first = asyncio.run(llm.run(REQUEST, PageType))
    second = asyncio.run(llm.run(REQUEST, PageType))
    assert len(primary.calls) == 1
    assert second.cache_hit
    assert second.output == first.output
    assert (second.cost_usd, second.latency_ms) == (first.cost_usd, first.latency_ms)


def test_replay_only_mode_never_calls_a_model() -> None:
    primary = FakeProvider("primary", "global", [reply()])
    with pytest.raises(CacheMissError):
        asyncio.run(gateway(primary, mode=LlmCacheMode.READ_ONLY).run(REQUEST, PageType))
    assert primary.calls == []


def test_a_route_that_could_send_data_outside_the_allowed_regions_stops_startup() -> None:
    with pytest.raises(ResidencyError, match="outside the allowed regions"):
        gateway(FakeProvider("primary", "global"), allowed=frozenset({"in"}))


def test_a_fallback_outside_the_allowed_regions_also_stops_startup() -> None:
    in_india = FakeProvider("primary", "in")
    abroad = FakeProvider("backup", "global")
    with pytest.raises(ResidencyError, match="backup"):
        gateway(in_india, abroad, route=BOTH, allowed=frozenset({"in"}))


@pytest.mark.parametrize(
    ("route", "message"),
    [("nobody:reader", "unknown provider"), ("primary:unpriced", "no price")],
)
def test_an_unknown_provider_or_an_unpriced_model_stops_startup(route: str, message: str) -> None:
    with pytest.raises(LlmConfigError, match=message):
        gateway(FakeProvider("primary", "global"), route=route)


class StallingProvider(FakeProvider):
    """Never answers in time."""

    async def generate(
        self,
        model: str,
        request: LlmRequest,
        output_type: type[BaseModel],
        listener: ReplyListener | None = None,
    ) -> Reply:
        await asyncio.sleep(60)
        return await super().generate(model, request, output_type)


class BrokenProvider(FakeProvider):
    """Fails in a way no adapter should: a bug, not a provider outage."""

    async def generate(
        self,
        model: str,
        request: LlmRequest,
        output_type: type[BaseModel],
        listener: ReplyListener | None = None,
    ) -> Reply:
        raise RuntimeError("adapter bug")


def test_a_model_that_does_not_answer_in_time_is_abandoned_for_the_next() -> None:
    calls = Calls()
    stalled = StallingProvider("primary", "global")
    backup = FakeProvider("backup", "global", [reply()])
    llm = gateway(stalled, backup, route=BOTH, sink=calls, timeout_s=0.05)
    result = asyncio.run(llm.run(REQUEST, PageType))
    assert result.model.provider == "backup"
    first = calls.records[0]
    assert (first.outcome, first.detail, first.cost_usd) == (
        "provider_error",
        "no answer within 0.05 s",
        Decimal(0),
    )


def test_a_timeout_on_every_model_can_be_retried_later() -> None:
    llm = gateway(StallingProvider("primary", "global"), timeout_s=0.05)
    with pytest.raises(LlmUnavailableError, match="no answer within") as caught:
        asyncio.run(llm.run(REQUEST, PageType))
    assert caught.value.retryable


def test_an_answer_cut_short_is_billed_but_never_used() -> None:
    calls = Calls()
    primary = FakeProvider("primary", "global", [reply(stop="max_tokens")])
    backup = FakeProvider("backup", "global", [reply("prescription")])
    llm = gateway(primary, backup, route=BOTH, sink=calls)
    result = asyncio.run(llm.run(REQUEST, PageType))
    assert (result.model.provider, result.output.doc_type) == ("backup", "prescription")
    first = calls.records[0]
    assert (first.outcome, first.detail, first.cost_usd) == (
        "incomplete",
        "stopped: max_tokens",
        Decimal("0.00102"),
    )


def test_a_refused_answer_on_every_model_is_not_worth_retrying() -> None:
    primary = FakeProvider("primary", "global", [reply(stop="refused")])
    with pytest.raises(LlmUnavailableError, match="stopped: refused") as caught:
        asyncio.run(gateway(primary).run(REQUEST, PageType))
    assert not caught.value.retryable


def test_a_schema_failure_names_the_field_but_never_the_value_read() -> None:
    calls = Calls()
    primary = FakeProvider("primary", "global", [reply("Ramesh Kumar")])  # a name, not a type
    with pytest.raises(LlmUnavailableError) as caught:
        asyncio.run(gateway(primary, sink=calls).run(REQUEST, PageType))
    detail = calls.records[0].detail
    assert "doc_type (literal_error)" in detail
    assert "Ramesh" not in detail
    assert "Ramesh" not in str(caught.value)


def test_an_adapter_bug_is_not_hidden_behind_a_fallback() -> None:
    broken = BrokenProvider("primary", "global")
    backup = FakeProvider("backup", "global", [reply()])
    with pytest.raises(RuntimeError, match="adapter bug"):
        asyncio.run(gateway(broken, backup, route=BOTH).run(REQUEST, PageType))
    assert backup.calls == []


def test_a_listener_hears_the_reply_grow_and_when_the_next_model_starts_again() -> None:
    heard: list[str] = []

    async def listen(so_far: str) -> None:
        heard.append(so_far)

    cut = FakeProvider("primary", "global", [reply("other", stop="max_tokens")])
    llm = gateway(cut, FakeProvider("backup", "global", [reply()]), route=BOTH)
    asyncio.run(llm.run(REQUEST, PageType, listen))
    first, second = heard.index(reply("other").json_text), len(heard) - 1
    assert heard[0] == ""
    assert (heard[first + 1], heard[second]) == ("", reply().json_text)
    assert heard[1:3] == ["{", '{"']

    heard.clear()
    asyncio.run(llm.run(REQUEST, PageType, listen))
    assert heard == ["", "", reply().json_text]  # the first is asked again; the second is on record
