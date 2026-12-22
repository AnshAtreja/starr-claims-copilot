"""Clauses 3.1, 3.2 and 5.2: the three rules that decide whether anything is payable."""

from datetime import date

from claims_core.adjudication import ClauseAnswer, FindingKind, Question
from claims_core.rules import exclusions, initial_waiting, specific_waiting
from claims_core.rules.state import Working

YOUNG = date(2026, 10, 1)  # first policy start: admissions in Oct/Nov 2026 are inside both waits


def kinds(state: Working, rule_id: str) -> list[FindingKind]:
    return [f.kind for f in state.findings if f.rule_id == rule_id]


def test_waiting_periods_are_noted_not_guessed_without_the_first_start_date(make_claim) -> None:
    state = Working.start(make_claim(first_start=None))
    for rule in (initial_waiting, specific_waiting):
        found = rule.apply(state).findings
        assert [(f.kind, f.clause_id) for f in found] == [(FindingKind.NOTE, found[0].clause_id)]
        assert "not verified" in found[0].text


def test_an_illness_within_30_days_of_the_first_start_is_rejected(make_claim) -> None:
    answer = ClauseAnswer(Question.ACCIDENT, False, source="model (verified)")
    claim = make_claim(first_start=date(2026, 11, 1), admission=date(2026, 11, 21),
                       answers={Question.ACCIDENT: answer})  # fmt: skip
    state = initial_waiting.apply(Working.start(claim))
    assert kinds(state, initial_waiting.RULE_ID) == [FindingKind.REJECT]
    assert state.findings[0].clause_id == "3.1"


def test_an_accident_within_30_days_is_exempt(make_claim) -> None:
    answer = ClauseAnswer(Question.ACCIDENT, True)
    claim = make_claim(first_start=date(2026, 11, 1), answers={Question.ACCIDENT: answer})
    assert kinds(initial_waiting.apply(Working.start(claim)), initial_waiting.RULE_ID) == [
        FindingKind.NOTE
    ]


def test_an_unsettled_accident_question_goes_to_an_officer(make_claim) -> None:
    claim = make_claim(first_start=date(2026, 11, 1))  # no answer at all
    state = initial_waiting.apply(Working.start(claim))
    assert kinds(state, initial_waiting.RULE_ID) == [FindingKind.OFFICER]


def test_after_30_days_the_initial_wait_is_over(make_claim) -> None:
    claim = make_claim(first_start=date(2026, 1, 1))
    assert initial_waiting.apply(Working.start(claim)).findings == ()


def test_a_listed_condition_within_24_months_is_rejected_naming_it(make_claim) -> None:
    answer = ClauseAnswer(Question.LISTED_CONDITION, True, "cataract")
    claim = make_claim(first_start=YOUNG, answers={Question.LISTED_CONDITION: answer})
    state = specific_waiting.apply(Working.start(claim))
    assert kinds(state, specific_waiting.RULE_ID) == [FindingKind.REJECT]
    assert "cataract" in state.findings[0].text
    assert state.findings[0].clause_id == "3.2"


def test_a_condition_not_listed_passes_the_specific_wait(make_claim) -> None:
    answer = ClauseAnswer(Question.LISTED_CONDITION, False)
    claim = make_claim(first_start=YOUNG, answers={Question.LISTED_CONDITION: answer})
    assert specific_waiting.apply(Working.start(claim)).findings == ()


def test_after_24_months_even_a_listed_condition_is_payable(make_claim) -> None:
    answer = ClauseAnswer(Question.LISTED_CONDITION, True, "cataract")
    claim = make_claim(first_start=date(2024, 11, 21), answers={Question.LISTED_CONDITION: answer})
    assert specific_waiting.apply(Working.start(claim)).findings == ()


def test_an_unsettled_condition_question_goes_to_an_officer(make_claim) -> None:
    state = specific_waiting.apply(Working.start(make_claim(first_start=YOUNG)))
    assert kinds(state, specific_waiting.RULE_ID) == [FindingKind.OFFICER]


def test_exclusions_reject_only_on_a_settled_answer(make_claim) -> None:
    assert exclusions.apply(Working.start(make_claim())).findings == ()
    settled = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    state = exclusions.apply(Working.start(make_claim(answers={Question.EXCLUSION: settled})))
    assert [(f.kind, f.text) for f in state.findings] == [
        (FindingKind.REJECT, "Excluded: cosmetic treatment")
    ]
    open_answer = ClauseAnswer(Question.EXCLUSION, None, "cosmetic treatment")
    state = exclusions.apply(Working.start(make_claim(answers={Question.EXCLUSION: open_answer})))
    assert kinds(state, exclusions.RULE_ID) == [FindingKind.OFFICER]
