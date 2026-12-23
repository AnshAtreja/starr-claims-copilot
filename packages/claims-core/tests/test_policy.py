"""The ruleset model, and the rulesets themselves checked against their own clause text."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from claims_core.citations import fold
from claims_core.policy import RoomLimit, RuleBook, Ruleset, inr


def test_money_in_a_ruleset_is_never_a_float() -> None:
    with pytest.raises(ValidationError, match="not floats"):
        RoomLimit(per_day=6000.5)  # type: ignore[arg-type]


def test_a_room_limit_has_exactly_one_basis() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        RoomLimit(per_day=Decimal(6000), percent_of_sum_insured=Decimal(1))
    assert RoomLimit(percent_of_sum_insured=Decimal(1)).daily(Decimal(500000)) == Decimal(5000)
    assert RoomLimit(percent_of_sum_insured=Decimal(1)).daily(None) is None


def test_a_ruleset_cannot_cite_a_clause_its_index_lacks(book: RuleBook) -> None:
    data = book.ruleset("smart", None).model_dump()  # type: ignore[union-attr]
    del data["clauses"]["4.3"]
    with pytest.raises(ValidationError, match=r"4\.3"):
        Ruleset.model_validate(data)


def test_plan_names_match_through_ocr_noise_but_not_vaguely(book: RuleBook) -> None:
    assert book.plan_for("Starr Smart Health") == "smart"
    assert book.plan_for("Starr Senlor Care") == "senior"
    assert book.plan_for("Health") is None
    assert book.plan_for(None) is None


@pytest.mark.parametrize("plan", ["smart", "family", "senior"])
def test_the_core_systems_name_for_a_plan_is_known_too(book: RuleBook, plan: str) -> None:
    assert book.plan_for(plan.upper()) == plan  # SMART, FAMILY and SENIOR, as GetPolicy says it


def test_the_version_in_force_on_the_admission_date_is_chosen(book: RuleBook) -> None:
    current = book.ruleset("smart", None)
    assert current is not None
    later = current.model_copy(update={"version": "smart-2027.1",
                                       "effective_from": date(2027, 1, 1)})  # fmt: skip
    both = RuleBook((current, later), book.terms)
    assert both.ruleset("smart", date(2026, 11, 21)) is current
    assert both.ruleset("smart", date(2027, 2, 1)) is later
    assert both.ruleset("smart", date(2025, 1, 1)) is None


def test_amounts_print_with_indian_grouping() -> None:
    assert inr(Decimal(40000)) == "INR 40,000"
    assert inr(Decimal(100000)) == "INR 1,00,000"
    assert inr(Decimal("1234567.5")) == "INR 12,34,567.50"
    assert inr(Decimal(500)) == "INR 500"


@pytest.mark.parametrize("plan", ["smart", "family", "senior"])
def test_every_parameter_is_stated_by_the_clause_it_sits_under(book: RuleBook, plan: str) -> None:
    """Catches transcription mistakes: each number and list in the YAML must be in its clause."""
    r = book.ruleset(plan, None)
    assert r is not None

    def says(clause: str, *phrases: str) -> None:
        for phrase in phrases:
            assert fold(phrase) in fold(r.clauses[clause]), (plan, clause, phrase)

    says(r.initial_waiting_period.clause, f"{r.initial_waiting_period.days} days")
    says(r.specific_waiting_period.clause, f"{r.specific_waiting_period.months} months",
         *r.specific_waiting_period.conditions)  # fmt: skip
    says(r.exclusions.clause, *r.exclusions.items)
    says(r.non_payable.clause, *r.non_payable.items)
    for limit in (r.room_rent.normal, r.room_rent.icu):
        if limit.per_day is not None:
            says(r.room_rent.clause, f"{inr(limit.per_day)} per day")
        else:
            says(r.room_rent.clause, f"{limit.percent_of_sum_insured}% of the sum insured")
    says(r.room_rent.clause, r.room_rent.phrase)
    rule = r.proportionate_deduction
    says(rule.clause, *rule.scaled.values(), *rule.not_scaled.values())
    for sub in r.sub_limits:
        says(sub.clause, f"{inr(sub.amount)} per {sub.per}", sub.condition)
    if r.co_pay.percent:
        says(r.co_pay.clause, f"{r.co_pay.percent}%")
    else:
        says(r.co_pay.clause, "No co-payment")
    if r.co_pay.from_age is not None:
        says(r.co_pay.clause, f"aged {r.co_pay.from_age} or above at admission")


def test_the_wording_table_only_names_items_the_plans_list(book: RuleBook) -> None:
    for r in book.rulesets:
        table_items = {e.item for e in book.terms.bill_lines if e.item}
        assert table_items == set(r.non_payable.items)
        assert set(r.specific_waiting_period.conditions) <= set(book.terms.conditions)
        assert {s.condition for s in r.sub_limits} <= set(book.terms.conditions)
        assert set(book.terms.exclusion_hints) == set(r.exclusions.items)
