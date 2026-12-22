"""What a fraud detector reports: a finding about the claim's documents, with its evidence.

A signal sends the claim to an officer, because clause 7.4 says claims on duplicate, altered or
inconsistent documents "will be investigated". It never changes an amount and never rejects.

A misread digit looks exactly like an altered one, so a detector reports only what a misread
cannot explain; each one says how it tells. A finding that fails that test can still be a page
problem (checks.py), which also goes to an officer, but it is not called fraud.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from claims_core.contract import FraudFlag

CLAUSE = "7.4"  # fraud and misrepresentation


@dataclass(frozen=True)
class Evidence:
    """One value behind a signal and, when it is printed on the claim's pages, where to look."""

    label: str
    value: str
    page_id: str | None = None
    field: str | None = None  # the field on that page, so the workbench can highlight it


@dataclass(frozen=True)
class Signal:
    code: FraudFlag
    version: str  # of the detector that raised it
    reason: str  # for the officer: amounts and claim ids, never names or dates of birth
    evidence: tuple[Evidence, ...]


def flags(signals: Iterable[Signal]) -> tuple[FraudFlag, ...]:
    """The flags a claim reports: each code once, in the brief's order."""
    raised = {signal.code for signal in signals}
    return tuple(flag for flag in FraudFlag if flag in raised)
