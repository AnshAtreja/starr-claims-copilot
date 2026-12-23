"""Only a decision the core does not have is sent again. Any other difference needs a person."""

from decimal import Decimal

import pytest

from claims_core.reconcile import Verdict, compare
from claims_core.submission import CoreClaim

OURS = Decimal("83767.00")


@pytest.mark.parametrize(
    ("reference", "held", "verdict"),
    [
        ("R1", CoreClaim("R1", "RECEIVED", Decimal(83767)), Verdict.SAME),
        ("R1", CoreClaim("R1", "RECEIVED", None), Verdict.SAME),  # the core shows no amount
        ("R1", None, Verdict.MISSING),  # the core lost it
        (None, None, Verdict.MISSING),  # it never arrived
        ("R1", CoreClaim("R1", "RECEIVED", Decimal(90000)), Verdict.DIFFERENT),
        ("R1", CoreClaim("R2", "RECEIVED", Decimal(83767)), Verdict.DIFFERENT),
        (None, CoreClaim("R2", "RECEIVED", Decimal(83767)), Verdict.DIFFERENT),  # typed in by hand?
    ],
)
def test_what_the_core_holds_against_what_we_sent(reference, held, verdict) -> None:
    assert compare(OURS, reference, held).verdict is verdict


def test_our_own_earlier_decision_may_be_replaced_and_anything_else_may_not() -> None:
    held = CoreClaim("R1", "RECEIVED", Decimal(90000))
    for ours in ("R2", None):  # confirmed once and lost since, or never delivered
        assert compare(OURS, ours, held, earlier=["R0", "R1"]).verdict is Verdict.MISSING
        assert compare(OURS, ours, held, earlier=["R0"]).verdict is Verdict.DIFFERENT


def test_the_detail_shows_both_amounts() -> None:
    held = CoreClaim("R1", "RECEIVED", Decimal(90000))
    assert compare(OURS, "R1", held).detail == "the core pays 90000.00, we decided 83767.00"
