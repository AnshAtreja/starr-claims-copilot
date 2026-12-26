"""The LLM gateway: the only way the system calls a model (AGENTS.md, rule 8).

For each request it walks the task's route, primary first, then each fallback. For each model it
replays a recorded reply when there is one; otherwise it calls the provider, validates the JSON
against the schema and records the reply. Callers receive validated objects, never free text,
with the model, region, cost and latency that produced them. Routes, prices and residency are
checked when the gateway is built, so a bad configuration stops the worker at startup instead of
failing, or sending data where it must not go, halfway through a claim.

Failure handling, in layers: an adapter retries a transient HTTP error once; the gateway gives
each model a time limit and moves to the next model on any known failure (a provider error, a
timeout, an answer cut short or refused, a reply outside the schema); when the whole route fails,
`LlmUnavailableError.retryable` tells the job queue whether a later retry can help. An exception
the gateway does not know is a bug: it propagates instead of being hidden behind a fallback.
"""

import asyncio
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, ValidationError

from claims_infra.errors import CacheMissError, LlmConfigError, LlmUnavailableError, ProviderError
from claims_infra.llm.cache import ReplyCache, cache_key
from claims_infra.llm.pricing import PriceTable
from claims_infra.llm.providers.base import LlmProvider
from claims_infra.llm.residency import ResidencyGuard
from claims_infra.llm.routing import RouteTable
from claims_infra.llm.types import LlmRequest, LlmResult, ModelRef, Reply, ReplyListener
from claims_infra.settings import LlmCacheMode

type Outcome = Literal["ok", "cache_hit", "invalid_output", "incomplete", "provider_error"]


@dataclass(frozen=True)
class LlmCall:
    """One attempt, for the cost and latency metrics. It never holds claim content.

    `cost_usd` is what the call costs when made live. A cache hit repeats the recorded cost, so
    evals report live-equivalent cost per claim; money actually spent excludes cache hits.
    """

    task: str
    model: str  # provider:model
    region: str
    prompt_version: str
    outcome: Outcome
    cost_usd: Decimal
    latency_ms: int
    detail: str = ""  # why an attempt failed, e.g. "HTTP 429 ..." or "stopped: max_tokens"


class CallSink(Protocol):
    """Where call records go: the llm_calls table in the worker, a list in tests."""

    def record(self, call: LlmCall) -> None: ...


class LlmGateway:
    def __init__(
        self,
        *,
        routes: RouteTable,
        providers: Mapping[str, LlmProvider],
        prices: PriceTable,
        guard: ResidencyGuard,
        cache: ReplyCache,
        cache_mode: LlmCacheMode,
        timeout_s: float,
        sink: CallSink | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._routes = routes
        self._providers = providers
        self._prices = prices
        self._cache = cache
        self._cache_mode = cache_mode
        self._sink = sink
        self._timeout_s = timeout_s
        self._clock = clock
        self._check_configuration(guard)

    def _check_configuration(self, guard: ResidencyGuard) -> None:
        """Every model a route can reach must be registered, priced and in an allowed region."""
        for ref in sorted(self._routes.all_refs(), key=str):
            provider = self._providers.get(ref.provider)
            if provider is None:
                raise LlmConfigError(f"{ref}: unknown provider {ref.provider!r}")
            self._prices.price(ref)
            guard.check(provider.name, provider.region)

    async def run[T: BaseModel](
        self, request: LlmRequest, output_type: type[T], listener: ReplyListener | None = None
    ) -> LlmResult[T]:
        """Answer with the first model on the task's route that returns a valid reply."""
        failures: list[str] = []
        retryable = False
        for ref in self._routes.chain(request.task):
            try:
                return await self._attempt(ref, request, output_type, listener)
            except CacheMissError as exc:
                failures.append(str(exc))
            except ProviderError as exc:
                failures.append(f"{ref}: {exc}")
                retryable = retryable or exc.retryable
            except ValidationError as exc:
                failures.append(f"{ref}: {schema_problem(exc, output_type)}")
        summary = f"{request.task.value}: " + "; ".join(failures)
        if self._cache_mode is LlmCacheMode.READ_ONLY:
            raise CacheMissError(summary)
        raise LlmUnavailableError(summary, retryable=retryable)

    async def _attempt[T: BaseModel](
        self,
        ref: ModelRef,
        request: LlmRequest,
        output_type: type[T],
        listener: ReplyListener | None,
    ) -> LlmResult[T]:
        key = cache_key(ref, request, output_type)
        if self._cache_mode is not LlmCacheMode.OFF:
            recorded = await self._cache.get(key)
            if recorded is not None:
                output = output_type.model_validate_json(recorded.json_text)
                if listener:
                    await listener("")
                    await listener(recorded.json_text)
                return self._finish(ref, request, output, recorded, cache_hit=True)
        if self._cache_mode is LlmCacheMode.READ_ONLY:
            raise CacheMissError(f"{ref}: no recorded reply")
        if listener:
            await listener("")
        reply = await self._call(ref, request, output_type, listener)
        cost = self._prices.cost_usd(ref, reply.usage)  # billed even when the reply is unusable
        if reply.stop != "end":
            detail = f"stopped: {reply.stop}"
            self._record(ref, request, "incomplete", cost, reply.latency_ms, detail)
            raise ProviderError(f"{detail}, before the answer was complete", retryable=False)
        try:
            output = output_type.model_validate_json(reply.json_text)
        except ValidationError as exc:
            problem = schema_problem(exc, output_type)
            self._record(ref, request, "invalid_output", cost, reply.latency_ms, problem)
            raise
        if self._cache_mode is LlmCacheMode.READ_WRITE:
            await self._cache.put(key, reply)
        return self._finish(ref, request, output, reply, cache_hit=False)

    async def _call(
        self,
        ref: ModelRef,
        request: LlmRequest,
        output_type: type[BaseModel],
        listener: ReplyListener | None,
    ) -> Reply:
        started = self._clock()
        provider = self._providers[ref.provider]
        try:
            async with asyncio.timeout(self._timeout_s):
                reply = await provider.generate(ref.model, request, output_type, listener)
        except TimeoutError:
            detail = f"no answer within {self._timeout_s:g} s"
            self._record(
                ref, request, "provider_error", Decimal(0), self._ms_since(started), detail
            )
            raise ProviderError(detail, retryable=True) from None
        except ProviderError as exc:
            self._record(
                ref, request, "provider_error", Decimal(0), self._ms_since(started), str(exc)
            )
            raise
        return replace(reply, latency_ms=self._ms_since(started))

    def _finish[T: BaseModel](
        self, ref: ModelRef, request: LlmRequest, output: T, reply: Reply, *, cache_hit: bool
    ) -> LlmResult[T]:
        cost = self._prices.cost_usd(ref, reply.usage)
        self._record(ref, request, "cache_hit" if cache_hit else "ok", cost, reply.latency_ms)
        return LlmResult(
            output=output,
            model=ref,
            region=self._providers[ref.provider].region,
            prompt_version=request.prompt_version,
            usage=reply.usage,
            cost_usd=cost,
            latency_ms=reply.latency_ms,
            cache_hit=cache_hit,
        )

    def _record(
        self,
        ref: ModelRef,
        request: LlmRequest,
        outcome: Outcome,
        cost: Decimal,
        latency_ms: int,
        detail: str = "",
    ) -> None:
        if self._sink is None:
            return
        call = LlmCall(
            task=request.task.value,
            model=str(ref),
            region=self._providers[ref.provider].region,
            prompt_version=request.prompt_version,
            outcome=outcome,
            cost_usd=cost,
            latency_ms=latency_ms,
            detail=detail,
        )
        self._sink.record(call)

    def _ms_since(self, started: float) -> int:
        return round((self._clock() - started) * 1000)


def schema_problem(exc: ValidationError, output_type: type[BaseModel]) -> str:
    """Which fields failed and how, never their values: a reply can contain claim data."""
    errors = exc.errors(include_url=False, include_context=False, include_input=False)
    places = [
        f"{'.'.join(str(part) for part in error['loc']) or '(whole reply)'} ({error['type']})"
        for error in errors[:5]
    ]
    more = f" and {len(errors) - 5} more" if len(errors) > 5 else ""
    return f"reply did not match {output_type.__name__}: {', '.join(places)}{more}"
