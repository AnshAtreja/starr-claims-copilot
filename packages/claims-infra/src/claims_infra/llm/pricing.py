"""List prices in USD per million tokens, versioned, so cost per claim is computed, not guessed."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from claims_infra.errors import LlmConfigError
from claims_infra.llm.types import ModelRef, Usage

_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: Decimal
    cached_input: Decimal
    output: Decimal

    def cost_usd(self, usage: Usage) -> Decimal:
        fresh = usage.input_tokens - usage.cached_input_tokens
        total = (
            fresh * self.input
            + usage.cached_input_tokens * self.cached_input
            + usage.output_tokens * self.output
        )
        return total / _MILLION


@dataclass(frozen=True)
class PriceTable:
    version: str  # reported with every cost figure
    prices: Mapping[str, Price]  # keyed by provider:model
    effective_from: date = date.min

    def price(self, ref: ModelRef) -> Price:
        price = self.prices.get(str(ref))
        if price is None:
            raise LlmConfigError(f"no price for {ref} in price table {self.version}")
        return price

    def cost_usd(self, ref: ModelRef, usage: Usage) -> Decimal:
        return self.price(ref).cost_usd(usage)


def _usd(input_: str, cached_input: str, output: str) -> Price:
    return Price(Decimal(input_), Decimal(cached_input), Decimal(output))


# Standard-tier list prices from each provider's pricing page, read on 22 Dec 2026 (sources in
# docs/adr/0008). Batch, flex and regional-processing rates differ. When a price changes, add a new
# table version instead of editing this one, so earlier eval reports keep their meaning.
PRICES_2026_12_22 = PriceTable(
    version="2026-12-22",
    effective_from=date(2026, 12, 22),
    prices={
        "openai:gpt-6-luna": _usd("0.10", "0.01", "0.50"),
        "openai:gpt-6.1-terra": _usd("1.00", "0.05", "5.00"),
        "openai:gpt-6.2-sol": _usd("2.00", "0.10", "10.00"),
        "openai:gpt-6.3-astra": _usd("8.00", "0.40", "40.00"),
        # Gemini API, paid tier; output prices include thinking tokens. From 12 Jan 2027 Gemini 4
        # cache writes cost 1.25x the input price; the API does not report writes separately.
        "gemini:gemini-3.1-flash-lite": _usd("0.25", "0.025", "1.50"),  # shuts down 7 May 2027
        "gemini:gemini-3.5-flash-lite": _usd("0.30", "0.03", "2.50"),
        "gemini:gemini-3.8-flash": _usd("0.75", "0.075", "3.75"),  # doubles on 1 Jan 2027
        "gemini:gemini-helium": _usd("1.50", "0.075", "7.50"),
        "gemini:gemini-4-hydrogen": _usd("1.50", "0.075", "7.50"),
        "gemini:gemini-4-neon": _usd("3.00", "0.15", "15.00"),
        "gemini:gemini-4-carbon": _usd("4.00", "0.20", "20.00"),
        # Claude API. The Haiku 5.5 price holds for prompts up to 100,000 tokens.
        "anthropic:claude-haiku-5-5": _usd("0.10", "0.01", "0.50"),
        "anthropic:claude-sonnet-5-5": _usd("2.00", "0.10", "10.00"),
        "anthropic:claude-opus-5-5": _usd("4.00", "0.20", "20.00"),
    },
)

# Announced on Google's pricing page: Gemini 3.8 Flash doubles from 1 Jan 2027.
PRICES_2027_01_01 = PriceTable(
    version="2027-01-01",
    effective_from=date(2027, 1, 1),
    prices={
        **PRICES_2026_12_22.prices,
        "gemini:gemini-3.8-flash": _usd("1.50", "0.15", "7.50"),
    },
)

PRICE_TABLES = (PRICES_2026_12_22, PRICES_2027_01_01)  # oldest first


def price_table_on(day: date) -> PriceTable:
    """The newest table in force on `day` (the first table for any earlier day)."""
    current = PRICE_TABLES[0]
    for table in PRICE_TABLES:
        if table.effective_from <= day:
            current = table
    return current
