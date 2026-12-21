from datetime import date
from decimal import Decimal

import pytest

from claims_infra.errors import LlmConfigError
from claims_infra.llm.pricing import PRICES_2026_12_22, Price, price_table_on
from claims_infra.llm.routing import routes_from_settings
from claims_infra.llm.types import ModelRef, Usage
from claims_infra.settings import Settings


def test_cached_input_is_charged_at_the_cached_rate() -> None:
    luna = Price(input=Decimal("0.10"), cached_input=Decimal("0.01"), output=Decimal("0.50"))
    usage = Usage(input_tokens=1_000_000, output_tokens=100_000, cached_input_tokens=200_000)
    # 800,000 fresh x $0.10 + 200,000 cached x $0.01 + 100,000 output x $0.50, per million
    assert luna.cost_usd(usage) == Decimal("0.132")


def test_every_default_route_is_priced() -> None:
    routes = routes_from_settings(Settings(_env_file=None))
    for ref in routes.all_refs():
        assert PRICES_2026_12_22.price(ref).output > 0


def test_routing_to_an_unpriced_model_is_a_configuration_error() -> None:
    with pytest.raises(LlmConfigError, match="no price"):
        PRICES_2026_12_22.price(ModelRef("openai", "gpt-unpriced"))


def test_a_scheduled_price_change_applies_from_its_date_without_rewriting_history() -> None:
    flash = ModelRef("gemini", "gemini-3.8-flash")
    assert price_table_on(date(2026, 12, 31)).price(flash).input == Decimal("0.75")
    assert price_table_on(date(2027, 1, 1)).price(flash).input == Decimal("1.50")
    assert PRICES_2026_12_22.price(flash).input == Decimal("0.75")  # old reports keep their prices
