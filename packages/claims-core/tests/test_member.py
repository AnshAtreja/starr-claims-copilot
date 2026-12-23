"""The member snapshot: the core system when it answers, the ID card when it does not."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from claims_core.checks import QUERY_TEXT, ProblemCode
from claims_core.member import (
    Member,
    NoRecord,
    PolicyRecord,
    age_on,
    policy_problems,
    resolve_member,
)
from claims_core.policy import RuleBook

ID_CARD = {"patient_name": "Nisha Karve", "plan": "Starr Smart Health", "sum_insured": "500000",
           "date_of_birth": "1965-11-22", "age": "61"}  # fmt: skip
RECORD = PolicyRecord("STH0000000", "Starr Smart Health", "Nisha Karve", 61, "F",
                      date(1965, 11, 22), Decimal(500000), date(2023, 4, 1))  # fmt: skip
ADMITTED = date(2026, 11, 21)


@pytest.fixture
def resolve(book: RuleBook):
    def member(documents, found) -> Member:
        return resolve_member(documents, found, plan_for=book.plan_for, admission=ADMITTED)

    return member


def test_age_counts_completed_years() -> None:
    assert age_on(date(1965, 11, 21), ADMITTED) == 61  # the 61st birthday itself
    assert age_on(date(1965, 11, 22), ADMITTED) == 60  # one day short


@pytest.mark.parametrize("missing", list(NoRecord))
def test_without_a_core_record_the_id_card_is_used_and_said_so(resolve, missing) -> None:
    member = resolve(ID_CARD, missing)
    assert (member.plan, member.sum_insured, member.age_at_admission) == (
        "smart", Decimal(500000), 60,
    )  # fmt: skip
    assert member.first_policy_start is None
    assert member.sources["plan"] == "ID card"
    assert member.notes == (
        f"{missing.value}: the first policy start date is unknown, so the waiting periods "
        "(clauses 3.1 and 3.2) are not verified",
    )


def test_the_core_record_wins_and_the_officer_is_told_where_the_card_differs(resolve) -> None:
    record = replace(RECORD, plan="Starr Senior Care", sum_insured=Decimal(1000000),
                     date_of_birth=date(1960, 1, 1))  # fmt: skip
    member = resolve(ID_CARD | {"age": "66"}, record)
    assert (member.plan, member.sum_insured, member.age_at_admission) == (
        "senior", Decimal(1000000), 66,
    )  # fmt: skip
    assert member.first_policy_start == date(2023, 4, 1)
    assert set(member.sources.values()) == {"core", "date of birth (core) and admission date"}
    assert [note.partition(";")[0] for note in member.notes] == [
        "the ID card shows another plan", "the ID card shows another sum insured",
        "the ID card shows another date of birth",
    ]  # fmt: skip


def test_a_core_record_that_agrees_with_the_card_needs_no_notes(resolve) -> None:
    assert resolve(ID_CARD, RECORD).notes == ()


def test_what_the_core_leaves_out_comes_from_the_card(resolve) -> None:
    bare = PolicyRecord("STH0000000", "Plan 7", "", None, None, None, None, None)
    member = resolve(ID_CARD, bare)
    assert (member.plan, member.sum_insured, member.age_at_admission) == (
        "smart", Decimal(500000), 60,
    )  # fmt: skip
    assert member.sources["first_policy_start"] == "not known"
    assert any("matches no ruleset" in note for note in member.notes)


def test_another_members_policy_goes_to_an_officer_and_lends_no_birth_date(resolve) -> None:
    record = replace(RECORD, member_name="Kishor Bhosale", date_of_birth=date(1950, 1, 1))
    (problem,) = policy_problems(record, "Nisha Karve")
    assert problem.code is ProblemCode.OTHER_MEMBER
    assert "Kishor" not in problem.detail + QUERY_TEXT[problem.code][0]  # no names in reasons
    member = resolve(ID_CARD, record)
    assert member.age_at_admission == 60  # the patient's own, from the card
    assert member.first_policy_start == date(2023, 4, 1)  # the policy's


@pytest.mark.parametrize(
    ("in_core", "patient"),
    [("NISHA KARVE", "Nisha Karve"), ("Mrs Nisha R Karve", "Nlsha Karve"), ("", "Nisha Karve"),
     ("Nisha Karve", None)],
)  # fmt: skip
def test_the_same_member_spelt_differently_or_unnamed_is_no_problem(in_core, patient) -> None:
    assert policy_problems(replace(RECORD, member_name=in_core), patient) == ()


def test_only_a_policy_the_core_does_not_know_is_a_problem() -> None:
    assert [p.code for p in policy_problems(NoRecord.UNKNOWN_POLICY, "Nisha Karve")] == [
        ProblemCode.POLICY_NOT_FOUND
    ]
    assert policy_problems(NoRecord.NO_ANSWER, "Nisha Karve") == ()  # not the claim's fault
    assert policy_problems(NoRecord.NOT_ASKED, "Nisha Karve") == ()


def test_a_printed_age_is_used_when_no_date_of_birth_is_known(resolve) -> None:
    documents = {"plan": "Starr Smart Health", "sum_insured": "500000", "age": "63"}
    assert resolve(documents, NoRecord.NOT_ASKED).age_at_admission == 63


def test_a_printed_age_far_from_the_date_of_birth_is_noted(resolve) -> None:
    member = resolve(ID_CARD | {"age": "47"}, NoRecord.NOT_ASKED)
    assert any("print age 47" in note for note in member.notes)


def test_an_unreadable_plan_is_left_unknown(resolve) -> None:
    member = resolve({"plan": None}, NoRecord.NOT_ASKED)
    assert (member.plan, member.sources["plan"]) == (None, "not found")
