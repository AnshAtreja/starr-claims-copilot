"""Model questions are asked only when the answer can change the outcome."""

from datetime import date

from claims_core.adjudication import Question, Stay, Treatment
from claims_core.member import Member
from claims_core.policy import RuleBook, Ruleset
from claims_core.screening import add_months, screen

ADMITTED = Stay(date(2026, 11, 21), date(2026, 11, 27), "Single room", None, 6)


def smart(book: RuleBook) -> Ruleset:
    ruleset = book.ruleset("smart", None)
    assert ruleset is not None
    return ruleset


def member(first_start: date | None) -> Member:
    return Member("smart", None, 50, first_start)


def treatment(diagnosis: str, icd10: str | None = None, hospital: str | None = None) -> Treatment:
    return Treatment(diagnosis, icd10, None, hospital)


def test_months_are_added_by_the_calendar() -> None:
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2024, 2, 29), 24) == date(2026, 2, 28)
    assert add_months(date(2024, 11, 21), 24) == date(2026, 11, 21)


def test_nothing_is_asked_without_the_first_policy_start(book: RuleBook) -> None:
    result = screen(treatment("Dengue fever"), member(None), ADMITTED, smart(book), book.terms)
    assert (dict(result.answers), result.to_ask) == ({}, ())


def test_nothing_is_asked_once_both_waits_are_over(book: RuleBook) -> None:
    old = member(date(2023, 1, 1))
    result = screen(treatment("Cataract", "H25.9"), old, ADMITTED, smart(book), book.terms)
    assert (dict(result.answers), result.to_ask) == ({}, ())


def test_a_young_policy_settles_listed_conditions_from_the_table(book: RuleBook) -> None:
    young = member(date(2026, 1, 1))  # 10 months: inside 3.2's 24 months, past 3.1's 30 days
    result = screen(treatment("Cataract", "H25.9"), young, ADMITTED, smart(book), book.terms)
    answer = result.answers[Question.LISTED_CONDITION]
    assert (answer.applies, answer.item, result.to_ask) == (True, "cataract", ())
    unclear = screen(treatment("Ureteric colic"), young, ADMITTED, smart(book), book.terms)
    assert unclear.to_ask == (Question.LISTED_CONDITION,)


def test_inside_30_days_an_injury_is_an_accident_and_an_illness_is_asked(book: RuleBook) -> None:
    new = member(date(2026, 11, 10))
    injury = screen(treatment("Fracture of radius", "S52.5"), new, ADMITTED, smart(book),
                    book.terms)  # fmt: skip
    assert injury.answers[Question.ACCIDENT].applies is True
    illness = screen(treatment("Dengue fever", "A90"), new, ADMITTED, smart(book), book.terms)
    assert Question.ACCIDENT in illness.to_ask


def test_nothing_is_asked_about_a_claim_that_the_table_already_rejects(book: RuleBook) -> None:
    """A hernia 11 days into cover: clause 3.2 rejects it, whether or not it was an accident."""
    new = member(date(2026, 11, 10))
    hernia = treatment("Inguinal hernia", "K40.9", hospital="City Hospital, Dubai")
    result = screen(hernia, new, ADMITTED, smart(book), book.terms)
    assert result.answers[Question.LISTED_CONDITION].applies is True
    assert result.to_ask == ()
    for question in (Question.ACCIDENT, Question.EXCLUSION):
        answer = result.answers[question]
        assert (answer.applies, answer.note) == (None, "not asked: clause 3.2 rejects the claim")


def test_an_exclusion_hint_asks_the_model_and_never_rejects_alone(book: RuleBook) -> None:
    cosmetic = screen(treatment("Rhinoplasty"), member(None), ADMITTED, smart(book), book.terms)
    assert cosmetic.to_ask == (Question.EXCLUSION,)
    assert cosmetic.hints[Question.EXCLUSION] == "cosmetic treatment"
    assert Question.EXCLUSION not in cosmetic.answers
    abroad = screen(treatment("Dengue fever", hospital="City Hospital, Dubai"), member(None),
                    ADMITTED, smart(book), book.terms)  # fmt: skip
    assert abroad.hints[Question.EXCLUSION] == "treatment outside India"
