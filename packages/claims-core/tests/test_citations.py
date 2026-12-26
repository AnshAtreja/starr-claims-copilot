"""A model's answer changes money only if its quote checks out against the clause index."""

from decimal import Decimal

from claims_core.adjudication import BillLine, Question
from claims_core.categories import LineCategory
from claims_core.citations import (
    AnswerProposal,
    LineProposal,
    quote_in_clause,
    verify_answer,
    verify_line,
)
from claims_core.policy import RuleBook, Ruleset
from claims_core.unanswered import NO_ANSWER

LINE = BillLine("bill.pdf#1", 3, "Attendant food & beverages", Decimal(450))


def smart(book: RuleBook) -> Ruleset:
    ruleset = book.ruleset("smart", None)
    assert ruleset is not None
    return ruleset


def proposal(**changes: object) -> LineProposal:
    base: dict[str, object] = {
        "category": "non_payable", "item": "diet charges for attendant", "clause_id": "5.1",
        "quote": "diet charges for attendant", "confidence": 0.9,
    }  # fmt: skip
    return LineProposal(**(base | changes))  # type: ignore[arg-type]


def test_quotes_match_ignoring_case_and_spacing_but_not_words(book: RuleBook) -> None:
    ruleset = smart(book)
    assert quote_in_clause(ruleset, "5.1", "Diet  charges for ATTENDANT")
    assert not quote_in_clause(ruleset, "5.1", "food charges for attendant")
    assert not quote_in_clause(ruleset, "5.1", "a")  # too short to mean anything
    assert not quote_in_clause(ruleset, "9.9", "gloves")


def test_a_well_cited_category_is_accepted(book: RuleBook) -> None:
    priced = verify_line(LINE, proposal(), smart(book))
    assert (priced.category, priced.source) == (LineCategory.NON_PAYABLE, "model (verified)")
    assert priced.citation is not None
    assert priced.citation.clause_id == "5.1"


def test_a_scaled_category_must_quote_its_own_words_in_4_2(book: RuleBook) -> None:
    line = BillLine("bill.pdf#1", 1, "Nursing care (ICU)", Decimal(900))
    good = LineProposal("nursing", None, "4.2", "nursing charges, doctor visit charges", 0.9)
    assert verify_line(line, good, smart(book)).category is LineCategory.NURSING
    wrong_words = LineProposal("nursing", None, "4.2", "doctor visit charges", 0.9)
    assert verify_line(line, wrong_words, smart(book)).category is None


def test_answers_that_fail_a_check_go_to_an_officer_with_the_reason(book: RuleBook) -> None:
    ruleset = smart(book)
    cases = {
        "the quote is not in clause 5.1": proposal(quote="attendant meals are not payable"),
        "cites clause 5.2, not 5.1": proposal(clause_id="5.2"),
        "is not a clause 5.1 item": proposal(item="attendant meals",
                                             quote="diet charges for attendant"),
        "below 0.7": proposal(confidence=0.4),
        "unknown category": proposal(category="food"),
    }  # fmt: skip
    for reason, bad in cases.items():
        priced = verify_line(LINE, bad, ruleset)
        assert priced.category is None, reason
        assert reason in priced.note, (reason, priced.note)
    assert verify_line(LINE, None, ruleset).source == "unresolved"


def test_a_clause_answer_must_name_a_listed_item_inside_its_quote(book: RuleBook) -> None:
    ruleset = smart(book)
    quote = "cataract, inguinal hernia, knee replacement, hysterectomy and kidney stones"
    good = AnswerProposal(True, "kidney stones", "3.2", quote, 0.95)
    answer = verify_answer(Question.LISTED_CONDITION, good, ruleset)
    assert (answer.applies, answer.item, answer.source) == (True, "kidney stones",
                                                            "model (verified)")  # fmt: skip
    not_listed = AnswerProposal(True, "renal calculi", "3.2", quote, 0.95)
    assert verify_answer(Question.LISTED_CONDITION, not_listed, ruleset).applies is None
    not_quoted = AnswerProposal(True, "cataract", "3.2", "kidney stones", 0.95)
    assert verify_answer(Question.LISTED_CONDITION, not_quoted, ruleset).applies is None
    other_clause = AnswerProposal(True, "cataract", "3.1", "cataract", 0.95)
    assert verify_answer(Question.LISTED_CONDITION, other_clause, ruleset).applies is None


def test_an_accepted_item_is_in_the_policys_own_words(book: RuleBook) -> None:
    """The rules look items up in the ruleset, so a model's capitals must not reach them."""
    ruleset = smart(book)
    placed = verify_line(LINE, proposal(item="Diet charges for Attendant"), ruleset)
    assert placed.item == "diet charges for attendant"
    quote = "Cosmetic treatment, self-inflicted injury and treatment outside India are excluded."
    named = AnswerProposal(True, "Cosmetic treatment", "5.2", quote, 0.99)
    assert verify_answer(Question.EXCLUSION, named, ruleset).item == "cosmetic treatment"


def test_a_cited_no_is_a_settled_answer(book: RuleBook) -> None:
    no = AnswerProposal(False, None, "5.2", "treatment outside India are excluded", 0.9)
    answer = verify_answer(Question.EXCLUSION, no, smart(book))
    assert (answer.applies, answer.source) == (False, "model (verified)")


def test_no_model_answer_is_unsettled(book: RuleBook) -> None:
    answer = verify_answer(Question.ACCIDENT, None, smart(book))
    assert (answer.applies, answer.note) == (None, NO_ANSWER)
