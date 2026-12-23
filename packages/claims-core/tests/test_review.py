"""What an officer may decide, and how it is measured against the copilot's draft.

The amounts are the insurer's own gold cases: CLM003 is billed 1,39,300 and pays 83,767.
"""

from dataclasses import replace
from decimal import Decimal

import pytest

from claims_core.contract import Decision, FraudFlag
from claims_core.review import (
    Action,
    Choice,
    Draft,
    Kind,
    NotAllowedError,
    ReasonCode,
    Role,
    Ruling,
    review,
)

LIMIT = Decimal(100000)
WHY = "The hospital confirmed the room rate by phone"
CLM003 = Draft(
    Decision.PARTIAL, Decimal(83767), billed=Decimal(139300), approve_min_percent=Decimal(95),
    reasons=("Payable as per policy",),
)  # fmt: skip
QUERIED = replace(CLM003, decision=Decision.QUERY, flags=(FraudFlag.TOTAL_MISMATCH,))


def pay(amount: int | str, reason: str = WHY, code: ReasonCode | None = ReasonCode.MISREAD,
        flags: tuple[FraudFlag, ...] = ()) -> Choice:  # fmt: skip
    return Choice(Action.PAY, Decimal(amount), reason, code, frozenset(flags))


def decide(draft: Draft, choice: Choice, *, role: Role = Role.OFFICER,
           current: tuple[Decision, Decimal] | None = None) -> Ruling:  # fmt: skip
    return review(draft, choice, role=role, limit=LIMIT, current=current)


def refused(draft: Draft, choice: Choice, **kwargs: object) -> dict[str, str]:
    """The part of the form each refusal is about, and what the officer is told."""
    with pytest.raises(NotAllowedError) as caught:
        decide(draft, choice, **kwargs)  # type: ignore[arg-type]
    return {refusal.field: refusal.message for refusal in caught.value.refusals}


def test_paying_what_the_draft_says_accepts_it_without_a_reason() -> None:
    ruling = decide(CLM003, Choice(Action.PAY, Decimal(83767)))
    assert ruling == Ruling(Decision.PARTIAL, Decimal(83767), Kind.ACCEPTED,
                            "Payable as per policy", None)  # fmt: skip


def test_a_note_on_an_accepted_draft_is_kept_with_the_drafts_reasons() -> None:
    ruling = decide(CLM003, Choice(Action.PAY, Decimal(83767), " Checked with the hospital "))
    assert ruling.kind is Kind.ACCEPTED
    assert ruling.remarks == "Payable as per policy; Checked with the hospital"


@pytest.mark.parametrize(
    ("amount", "expected"),
    [(139300, Decision.APPROVE), (132335, Decision.APPROVE), (132334, Decision.PARTIAL)],
)
def test_code_decides_whether_a_payment_is_an_approval(amount: int, expected: Decision) -> None:
    """95% of 1,39,300 is 1,32,335, the same line the copilot's own drafts are held to."""
    assert decide(CLM003, pay(amount), role=Role.SUPERVISOR).decision is expected


def test_another_amount_is_an_override_with_the_officers_words_as_remarks() -> None:
    ruling = decide(CLM003, pay(90000))
    assert ruling == Ruling(Decision.PARTIAL, Decimal(90000), Kind.OVERRIDDEN, WHY,
                            ReasonCode.MISREAD)  # fmt: skip


def test_rejecting_pays_nothing_and_a_query_keeps_the_amount_worked_out() -> None:
    reject = decide(CLM003, Choice(Action.REJECT, None, WHY, ReasonCode.WRONG_RULE))
    query = decide(CLM003, Choice(Action.QUERY, None, WHY, ReasonCode.OTHER))
    assert (reject.decision, reject.payable) == (Decision.REJECT, 0)
    assert (query.decision, query.payable) == (Decision.QUERY, Decimal(83767))
    assert reject.kind is query.kind is Kind.OVERRIDDEN


def test_answering_a_query_is_not_an_override() -> None:
    """The copilot gave no answer, so paying even its own amount has to be explained."""
    flag = (FraudFlag.TOTAL_MISMATCH,)
    ruling = decide(QUERIED, pay(83767, code=ReasonCode.DOUBT_CLEARED, flags=flag))
    assert (ruling.decision, ruling.kind) == (Decision.PARTIAL, Kind.SETTLED)
    unexplained = refused(QUERIED, pay(83767, reason="", code=None, flags=flag))
    assert set(unexplained) == {"reason", "reason_code"}


def test_sending_a_drafted_query_accepts_it() -> None:
    sent = decide(QUERIED, Choice(Action.QUERY, checked_flags=frozenset(QUERIED.flags)))
    assert (sent.decision, sent.payable, sent.kind) == (
        Decision.QUERY, Decimal(83767), Kind.ACCEPTED,
    )  # fmt: skip


@pytest.mark.parametrize("reason", ["", "   ", "ok", "  looks ok  "])
def test_departing_from_the_draft_needs_a_real_reason(reason: str) -> None:
    assert "reason" in refused(CLM003, pay(90000, reason=reason))


def test_every_flag_must_be_checked_whatever_is_decided() -> None:
    two = replace(QUERIED, flags=(FraudFlag.TOTAL_MISMATCH, FraudFlag.DUPLICATE_BILL))
    only_one = Choice(Action.QUERY, checked_flags=frozenset({FraudFlag.TOTAL_MISMATCH}))
    assert set(refused(two, only_one)) == {"checked_flags"}
    both = Choice(Action.QUERY, checked_flags=frozenset(two.flags))
    assert decide(two, both).decision is Decision.QUERY


@pytest.mark.parametrize(
    ("amount", "words"),
    [
        (None, "Enter the amount"),
        ("0", "reject"),
        ("-5", "reject"),
        ("83767.50", "whole rupees"),
        ("139301", "more than the INR 1,39,300 billed"),
    ],
)
def test_an_amount_that_cannot_be_paid_is_refused(amount: str | None, words: str) -> None:
    choice = Choice(Action.PAY, Decimal(amount) if amount else None, WHY, ReasonCode.MISREAD)
    assert words in refused(CLM003, choice, role=Role.SUPERVISOR)["amount"]


def test_a_bill_with_an_unreadable_amount_does_not_cap_the_payment() -> None:
    """What we could add up is less than what was billed; the officer can read the page."""
    unread = replace(CLM003, unread=True)
    assert decide(unread, pay(140000), role=Role.SUPERVISOR).payable == 140000


def test_paying_more_than_the_limit_against_the_draft_needs_a_supervisor() -> None:
    assert "supervisor" in refused(CLM003, pay(100001))["amount"]
    assert decide(CLM003, pay(100000)).kind is Kind.OVERRIDDEN
    assert decide(CLM003, pay(100001), role=Role.SUPERVISOR).payable == 100001


def test_an_officer_may_accept_a_draft_above_the_limit() -> None:
    large = replace(CLM003, payable=Decimal(120000))
    assert decide(large, Choice(Action.PAY, Decimal(120000))).kind is Kind.ACCEPTED


@pytest.mark.parametrize("action", [Action.QUERY, Action.REJECT])
def test_an_officer_may_question_or_reject_a_claim_above_the_limit(action: Action) -> None:
    """The limit is on what they pay: a doubt about a large claim does not wait for a supervisor."""
    large = replace(CLM003, payable=Decimal(120000))
    ruling = decide(large, Choice(action, None, WHY, ReasonCode.NEW_INFORMATION))
    assert ruling.decision.value == action.value


def test_changing_a_decision_is_always_explained_even_back_to_the_draft() -> None:
    earlier = (Decision.REJECT, Decimal(0))
    assert set(refused(CLM003, Choice(Action.PAY, Decimal(83767)), current=earlier)) == {
        "reason", "reason_code",
    }  # fmt: skip
    back = decide(CLM003, pay(83767), current=earlier)
    assert (back.kind, back.remarks) == (Kind.ACCEPTED, f"Payable as per policy; {WHY}")


def test_the_same_decision_twice_is_refused() -> None:
    same = refused(CLM003, pay(83767), current=(Decision.PARTIAL, Decimal(83767)))
    assert "already" in same["action"]


def test_all_refusals_come_at_once() -> None:
    nothing_right = Choice(Action.PAY, Decimal(500000))
    assert set(refused(QUERIED, nothing_right)) == {
        "amount", "reason", "reason_code", "checked_flags",
    }  # fmt: skip
