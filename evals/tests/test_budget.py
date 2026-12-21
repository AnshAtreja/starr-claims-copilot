from decimal import Decimal

from claims_evals.budget import SpendGuard, spent_usd
from claims_infra.llm.gateway import LlmCall


def call(cost: str, outcome: str = "ok") -> LlmCall:
    return LlmCall("extract_page", "gemini:x", "in", "v1", outcome, Decimal(cost), 100)  # type: ignore[arg-type]


def test_cache_hits_cost_nothing_but_failed_live_calls_do() -> None:
    calls = [call("0.02"), call("0.02", "cache_hit"), call("0.01", "invalid_output")]
    assert spent_usd(calls) == Decimal("0.03")


def test_a_claim_starts_only_if_the_dearest_claim_so_far_still_fits() -> None:
    guard = SpendGuard(Decimal("0.10"))
    assert guard.can_afford_next()  # the first claim always runs
    guard.add_claim([call("0.04")])
    assert guard.can_afford_next()  # 0.04 spent + 0.04 dearest <= 0.10
    guard.add_claim([call("0.03")])
    assert not guard.can_afford_next()  # 0.07 + 0.04 > 0.10: stop before passing the cap
    assert guard.spent_usd == Decimal("0.07")


def test_no_cap_never_stops() -> None:
    guard = SpendGuard(None)
    guard.add_claim([call("5")])
    assert guard.can_afford_next()
