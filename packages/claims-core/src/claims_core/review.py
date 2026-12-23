"""What a person may decide about a claim, measured against the copilot's draft.

The officer chooses to pay an amount, to reject the claim or to query it. The rest follows from
rules, so code works it out: whether a payment is `approve` or `partial`, how the decision compares
with the draft, what must be explained, and when it takes a supervisor.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from claims_core.contract import Decision, FraudFlag
from claims_core.decision import approve_or_partial
from claims_core.errors import ClaimsError
from claims_core.policy import inr

MIN_REASON = 10  # characters: enough to rule out "ok"


class Role(StrEnum):
    OFFICER = "officer"
    SUPERVISOR = "supervisor"


class Action(StrEnum):
    PAY = "pay"
    REJECT = "reject"
    QUERY = "query"


class Kind(StrEnum):
    """How a person's decision compares with the draft."""

    ACCEPTED = "accepted"  # the draft's decision and amount
    SETTLED = "settled"  # the draft was a query, which the officer has answered
    OVERRIDDEN = "overridden"  # the copilot had an answer, and the officer gave another


class ReasonCode(StrEnum):
    """Why a decision departs from the draft, so the causes can be counted. The officer's own
    words go with it."""

    MISREAD = "misread"  # the copilot misread a document
    WRONG_RULE = "wrong_rule"  # a policy rule was applied wrongly
    DOUBT_CLEARED = "doubt_cleared"  # the documents were questioned, checked and found genuine
    DOUBT_CONFIRMED = "doubt_confirmed"  # they were questioned, checked and are not
    NEW_INFORMATION = "new_information"  # the hospital or the member told us more
    EXCEPTION = "exception"  # the insurer makes an exception to the policy
    OTHER = "other"


@dataclass(frozen=True)
class Draft:
    """What the officer is looking at."""

    decision: Decision
    payable: Decimal
    billed: Decimal
    approve_min_percent: Decimal  # from the ruleset that priced the claim
    reasons: tuple[str, ...] = ()
    flags: tuple[FraudFlag, ...] = ()
    unread: bool = False  # an amount on a bill could not be read, so `billed` is too low


@dataclass(frozen=True)
class Choice:
    action: Action
    amount: Decimal | None = None  # when paying
    reason: str = ""
    reason_code: ReasonCode | None = None
    checked_flags: frozenset[FraudFlag] = frozenset()


@dataclass(frozen=True)
class Ruling:
    """The decision to record, and to send to the core with its remarks."""

    decision: Decision
    payable: Decimal
    kind: Kind
    remarks: str
    reason_code: ReasonCode | None


@dataclass(frozen=True)
class Refusal:
    field: str  # the part of the form it is about
    message: str


class NotAllowedError(ClaimsError):
    """The decision breaks a rule. Every rule it breaks is listed."""

    def __init__(self, refusals: tuple[Refusal, ...]) -> None:
        super().__init__("; ".join(refusal.message for refusal in refusals))
        self.refusals = refusals


def review(
    draft: Draft,
    choice: Choice,
    *,
    role: Role,
    limit: Decimal,  # an officer may not pay more than this against the draft
    current: tuple[Decision, Decimal] | None,  # the claim's decision so far, if it has one
) -> Ruling:
    unpayable = _unpayable(draft, choice)
    decision, payable = _meaning(draft, choice)
    kind = _compare(draft, decision, payable)
    explain = kind is not Kind.ACCEPTED or current is not None
    own_amount = choice.action is Action.PAY and kind is not Kind.ACCEPTED
    refusals = [
        *_unchecked(draft, choice),
        *(_unexplained(choice) if explain else ()),
    ]
    if unpayable:
        refusals.append(Refusal("amount", unpayable))
    elif current == (decision, payable):
        refusals.append(Refusal("action", "That is already the decision on this claim"))
    elif own_amount and payable > limit and role is not Role.SUPERVISOR:
        message = f"Paying more than {inr(limit)} against the draft needs a supervisor"
        refusals.append(Refusal("amount", message))
    if refusals:
        raise NotAllowedError(tuple(refusals))
    words = choice.reason.strip()
    remarks = (*draft.reasons, words) if kind is Kind.ACCEPTED else (words,)
    code = choice.reason_code if explain else None
    return Ruling(decision, payable, kind, "; ".join(r for r in remarks if r), code)


def _meaning(draft: Draft, choice: Choice) -> tuple[Decision, Decimal]:
    if choice.action is Action.REJECT:
        return Decision.REJECT, Decimal(0)
    if choice.action is Action.QUERY:  # the amount worked out so far goes with the question
        return Decision.QUERY, draft.payable
    amount = choice.amount or Decimal(0)
    return approve_or_partial(amount, draft.billed, draft.approve_min_percent), amount


def _compare(draft: Draft, decision: Decision, payable: Decimal) -> Kind:
    if (decision, payable) == (draft.decision, draft.payable):
        return Kind.ACCEPTED
    return Kind.SETTLED if draft.decision is Decision.QUERY else Kind.OVERRIDDEN


def _unpayable(draft: Draft, choice: Choice) -> str | None:
    """Why the amount cannot be paid by anyone, or None."""
    if choice.action is not Action.PAY:
        return None
    if choice.amount is None:
        return "Enter the amount to pay"
    if choice.amount <= 0:
        return "To pay nothing, reject the claim"
    if choice.amount != choice.amount.to_integral_value():
        return "Enter whole rupees"
    if choice.amount > draft.billed and not draft.unread:
        return f"{inr(choice.amount)} is more than the {inr(draft.billed)} billed"
    return None


def _unchecked(draft: Draft, choice: Choice) -> Iterator[Refusal]:
    if any(flag not in choice.checked_flags for flag in draft.flags):
        yield Refusal("checked_flags", "Check every flag before deciding, and tick it")


def _unexplained(choice: Choice) -> Iterator[Refusal]:
    if len(choice.reason.strip()) < MIN_REASON:
        yield Refusal("reason", "Say why in a few words; the reason is kept with the decision")
    if choice.reason_code is None:
        yield Refusal("reason_code", "Choose what kind of reason it is")
