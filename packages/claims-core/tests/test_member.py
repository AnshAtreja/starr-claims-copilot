"""The member snapshot: the core system when it answers, the ID card when it does not."""

from datetime import date
from decimal import Decimal

from claims_core.member import PolicyRecord, age_on, resolve_member
from claims_core.policy import RuleBook

ID_CARD = {"plan": "Starr Smart Health", "sum_insured": "500000",
           "date_of_birth": "1965-11-22", "age": "61"}  # fmt: skip
ADMITTED = date(2026, 11, 21)


def test_age_counts_completed_years() -> None:
    assert age_on(date(1965, 11, 21), ADMITTED) == 61  # the 61st birthday itself
    assert age_on(date(1965, 11, 22), ADMITTED) == 60  # one day short


def test_without_the_core_the_id_card_is_used_and_said_so(book: RuleBook) -> None:
    member = resolve_member(ID_CARD, None, plan_for=book.plan_for, admission=ADMITTED)
    assert (member.plan, member.sum_insured, member.age_at_admission) == (
        "smart", Decimal(500000), 60,
    )  # fmt: skip
    assert member.first_policy_start is None
    assert member.sources["plan"] == "ID card"
    assert any("core system not consulted" in note for note in member.notes)


def test_the_core_record_wins_and_brings_the_first_policy_start(book: RuleBook) -> None:
    record = PolicyRecord("STH0000000", "Starr Senior Care", "Member", 66, "F",
                          date(1960, 1, 1), Decimal(1000000), date(2023, 4, 1))  # fmt: skip
    member = resolve_member(ID_CARD, record, plan_for=book.plan_for, admission=ADMITTED)
    assert (member.plan, member.sum_insured, member.age_at_admission) == (
        "senior", Decimal(1000000), 66,
    )  # fmt: skip
    assert member.first_policy_start == date(2023, 4, 1)
    assert member.sources["first_policy_start"] == "core"


def test_a_printed_age_is_used_when_no_date_of_birth_is_known(book: RuleBook) -> None:
    documents = {"plan": "Starr Smart Health", "sum_insured": "500000", "age": "63"}
    member = resolve_member(documents, None, plan_for=book.plan_for, admission=ADMITTED)
    assert member.age_at_admission == 63


def test_a_printed_age_far_from_the_date_of_birth_is_noted(book: RuleBook) -> None:
    documents = ID_CARD | {"age": "47"}
    member = resolve_member(documents, None, plan_for=book.plan_for, admission=ADMITTED)
    assert any("print age 47" in note for note in member.notes)


def test_an_unreadable_plan_is_left_unknown(book: RuleBook) -> None:
    member = resolve_member({"plan": None}, None, plan_for=book.plan_for, admission=ADMITTED)
    assert (member.plan, member.sources["plan"]) == (None, "not found")
