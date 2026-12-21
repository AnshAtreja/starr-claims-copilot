"""Builds the LLM gateway from settings: the one place that knows which adapter serves a provider.

Only providers that some route uses are built, so a provider nobody routes to needs no key. A
route to a provider without an adapter, a missing key or an undeclared paid tier stops startup
with a message that says what to set.
"""

from datetime import date

from claims_infra.errors import LlmConfigError
from claims_infra.llm.cache import ReplyCache
from claims_infra.llm.gateway import CallSink, LlmGateway
from claims_infra.llm.pricing import price_table_on
from claims_infra.llm.providers.base import LlmProvider
from claims_infra.llm.providers.gemini import GeminiProvider, build_gemini_client
from claims_infra.llm.residency import ResidencyGuard
from claims_infra.llm.routing import RouteTable, routes_from_settings
from claims_infra.settings import Settings


def build_gateway(
    settings: Settings, *, cache: ReplyCache, today: date, sink: CallSink | None = None
) -> LlmGateway:
    """The gateway the worker and API use. `today` picks the price table in force."""
    routes = routes_from_settings(settings)
    return LlmGateway(
        routes=routes,
        providers=build_providers(settings, routes),
        prices=price_table_on(today),
        guard=ResidencyGuard(settings.allowed_regions),
        cache=cache,
        cache_mode=settings.llm_cache_mode,
        sink=sink,
        timeout_s=settings.llm_timeout_seconds,
    )


def build_providers(settings: Settings, routes: RouteTable) -> dict[str, LlmProvider]:
    """One adapter for each provider that a route, or a fallback, uses."""
    names = sorted({ref.provider for ref in routes.all_refs()})
    return {name: _provider(name, settings) for name in names}


def _provider(name: str, settings: Settings) -> LlmProvider:
    if name == "gemini":
        return _gemini(settings)
    raise LlmConfigError(
        f"no adapter for provider {name!r} yet: route its tasks to gemini, or add the adapter "
        "in claims_infra/llm/providers/ (ADR-0008)"
    )


def _gemini(settings: Settings) -> GeminiProvider:
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value().strip():
        raise LlmConfigError(
            "a route uses gemini but GEMINI_API_KEY is not set: put the key in .env "
            "(copy .env.example), never in code"
        )
    if not settings.gemini_paid_tier:
        raise LlmConfigError(
            "GEMINI_PAID_TIER is not true: on the free tier Google may use prompts to improve its "
            "products, so turn billing on for the key's project, then set GEMINI_PAID_TIER=true"
        )
    client = build_gemini_client(
        settings.gemini_api_key.get_secret_value().strip(), timeout_s=settings.llm_timeout_seconds
    )
    return GeminiProvider(client, region=settings.llm_region_gemini)
