"""A spending cap for paid eval runs, and the options that ask for one.

A claim starts only if the dearest claim so far would still fit under the cap, so a run stops
before it can pass its budget rather than after. Replays from the cache cost nothing and do not
count; the first claim always runs, because nothing is known about its cost yet.
"""

import argparse
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from claims_infra.llm.gateway import LlmCall


def parse_with_budget(
    parser: argparse.ArgumentParser, argv: Sequence[str] | None
) -> argparse.Namespace:
    """The arguments of an eval that can ask models: free unless told otherwise, then with a cap."""
    parser.add_argument(
        "--allow-spend", action="store_true", help="call models for unrecorded replies"
    )
    parser.add_argument(
        "--max-spend-inr", type=Decimal, help="required with --allow-spend: the run's budget in ₹"
    )
    args = parser.parse_args(argv)
    if args.allow_spend and args.max_spend_inr is None:
        parser.error("--allow-spend needs --max-spend-inr: a paid run always has a budget")
    return args


def spent_usd(calls: Iterable[LlmCall]) -> Decimal:
    """Money actually paid: every live call, failed ones included; cache hits are free."""
    return sum((c.cost_usd for c in calls if c.outcome != "cache_hit"), Decimal(0))


@dataclass
class SpendGuard:
    max_usd: Decimal | None  # None: no cap (replay-only runs, which cannot spend)
    spent_usd: Decimal = Decimal(0)
    dearest_claim_usd: Decimal = Decimal(0)

    def add_claim(self, calls: Iterable[LlmCall]) -> None:
        cost = spent_usd(calls)
        self.spent_usd += cost
        self.dearest_claim_usd = max(self.dearest_claim_usd, cost)

    def can_afford_next(self) -> bool:
        if self.max_usd is None:
            return True
        return self.spent_usd + self.dearest_claim_usd <= self.max_usd
