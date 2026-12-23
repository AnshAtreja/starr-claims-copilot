"""Does the insurer's core system hold the decision we sent? (ARCHITECTURE section 9)

Only a decision the core does not have is sent again: it has nothing for the claim, or still the
decision ours replaced. When it holds something we never sent, a person looks: it may have been
changed there on purpose, and a second submission could pay twice.
"""

from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from claims_core.submission import CoreClaim


class Verdict(StrEnum):
    SAME = "same"
    MISSING = "missing"  # the core does not have our decision: safe to send again
    DIFFERENT = "different"  # it has one that is not ours: an officer looks


@dataclass(frozen=True)
class Comparison:
    verdict: Verdict
    detail: str = ""  # amounts and references only


def compare(
    payable: Decimal, reference: str | None, held: CoreClaim | None, earlier: Collection[str] = ()
) -> Comparison:
    """`reference` is what the core answered when it took our decision, None if it never did;
    `earlier` is what it answered for the claim's decisions that this one replaced."""
    if held is None:
        return Comparison(Verdict.MISSING, "the core has no decision for this claim")
    if held.reference in earlier:
        detail = f"the core still has our earlier decision, {held.reference}"
        return Comparison(Verdict.MISSING, detail)
    if reference is None:
        detail = f"the core has {held.reference}, but never confirmed our decision"
        return Comparison(Verdict.DIFFERENT, detail)
    if held.reference != reference:
        detail = f"the core's latest is {held.reference}, ours is {reference}"
        return Comparison(Verdict.DIFFERENT, detail)
    if held.payable is not None and held.payable != payable:
        detail = f"the core pays {held.payable:.2f}, we decided {payable:.2f}"
        return Comparison(Verdict.DIFFERENT, detail)
    return Comparison(Verdict.SAME)
