"""Building the gateway from settings: what stops startup, and with which message."""

from datetime import date

import pytest
from pydantic import SecretStr

from claims_infra.errors import LlmConfigError
from claims_infra.llm.cache import InMemoryReplyCache
from claims_infra.llm.factory import build_gateway, build_providers
from claims_infra.llm.routing import routes_from_settings
from claims_infra.settings import Settings

TODAY = date(2026, 12, 22)


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "gemini_api_key": SecretStr("test-key"),
        "gemini_paid_tier": True,
        **overrides,
    }
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_the_default_routes_build_a_gateway_without_any_network_call() -> None:
    build_gateway(settings(), cache=InMemoryReplyCache(), today=TODAY)


@pytest.mark.parametrize("key", [None, SecretStr(""), SecretStr("  ")])
def test_a_missing_gemini_key_stops_startup_and_says_where_to_put_it(key: object) -> None:
    with pytest.raises(LlmConfigError, match=r"GEMINI_API_KEY is not set.*\.env"):
        build_gateway(settings(gemini_api_key=key), cache=InMemoryReplyCache(), today=TODAY)


def test_a_free_tier_gemini_key_is_refused() -> None:
    with pytest.raises(LlmConfigError, match="GEMINI_PAID_TIER"):
        build_gateway(settings(gemini_paid_tier=False), cache=InMemoryReplyCache(), today=TODAY)


def test_a_provider_without_an_adapter_stops_startup() -> None:
    chosen = settings(llm_fallback_route="openai:gpt-6-luna")
    with pytest.raises(LlmConfigError, match="no adapter for provider 'openai'"):
        build_gateway(chosen, cache=InMemoryReplyCache(), today=TODAY)


def test_only_routed_providers_are_built_so_unused_ones_need_no_key() -> None:
    chosen = settings()
    providers = build_providers(chosen, routes_from_settings(chosen))
    assert set(providers) == {"gemini"}
    assert chosen.openai_api_key is None
    assert chosen.anthropic_api_key is None
