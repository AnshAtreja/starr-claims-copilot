"""CR-001, part 1: what makes a claim a day-care claim, and what that changes."""

from datetime import date
from decimal import Decimal

import pytest

from claims_core.adjudication import ClauseAnswer, FindingKind, Question
from claims_core.contract import ClaimType, Decision
from claims_core.decision import decide
from claims_core.engine import adjudicate

LAST_DAY, FIRST_DAY = date(2026, 12, 31), date(2027, 1, 1)
ABOVE_THE_LIMIT = [("Room rent", "18000"), ("Nursing charges", "4500"), ("OT charges", "9000"),
                   ("Pharmacy", "3000"), ("Gloves", "500")]  # fmt: skip
ROOM = ("Single room", "18000", 1)  # Smart pays 1% of the sum insured: Rs 10,000 a day here


def one_day(make_claim, admitted: date = FIRST_DAY, **changed):
    given = {"room": ROOM, "discharge": admitted, "diagnosis": "Chronic tonsillitis",
             "procedure": "Tonsillectomy", "network": True}  # fmt: skip
    return make_claim(lines=ABOVE_THE_LIMIT, admission=admitted, **(given | changed))


def findings(claim, kind: FindingKind) -> list[str]:
    return [f.text for f in adjudicate(claim).findings if f.kind is kind]


@pytest.mark.parametrize(
    ("discharge", "says_day_care", "expected", "reason"),
    [
        (FIRST_DAY, False, "daycare", "Day-care claim: admitted and discharged on the same date"),
        (FIRST_DAY, True, "daycare", "Day-care claim: the discharge summary says so"),
        (date(2027, 1, 2), True, "daycare", "Day-care claim: the discharge summary says so"),
        (date(2027, 1, 2), False, "inpatient", "Inpatient claim"),
        (None, False, "inpatient", "Inpatient claim"),
    ],
)
def test_either_sign_makes_a_day_care_claim(
    make_claim, discharge: date | None, says_day_care: bool, expected: str, reason: str
) -> None:
    claim = one_day(make_claim, discharge=discharge, says_day_care=says_day_care)
    assert adjudicate(claim).claim_type == expected
    assert findings(claim, FindingKind.CLAIM_TYPE) == [reason]


def test_a_day_care_claim_has_no_room_rent_limit_and_nothing_is_scaled(make_claim) -> None:
    result = adjudicate(one_day(make_claim))
    assert [line.payable for line in result.lines] == [18000, 4500, 9000, 3000, 0]  # 5.1 applies
    room = result.lines[0].steps[0]
    assert (room.clause_id, room.note) == ("CR-001.1", "no room rent limit on a day-care claim")
    night = adjudicate(one_day(make_claim, discharge=date(2027, 1, 2)))
    assert [line.payable for line in night.lines] == [10000, 2500, 5000, 3000, 0]  # 10 / 18


def test_the_day_before_the_same_claim_is_an_inpatient_claim_under_the_old_rules(
    make_claim,
) -> None:
    result = adjudicate(one_day(make_claim, LAST_DAY, says_day_care=True))
    assert (result.ruleset_version, result.claim_type) == ("smart-2026.1", ClaimType.INPATIENT)
    assert [line.payable for line in result.lines] == [10000, 2500, 5000, 3000, 0]
    assert adjudicate(one_day(make_claim)).ruleset_version == "smart-2027.1"


def test_several_room_lines_are_no_question_on_a_day_care_claim(make_claim) -> None:
    lines = [("Room rent", "9000"), ("Bed charges", "4000")]
    claim = make_claim(lines=lines, room=None, admission=FIRST_DAY, discharge=FIRST_DAY,
                       network=True)  # fmt: skip
    assert adjudicate(claim).payable == Decimal(13000)
    assert findings(claim, FindingKind.OFFICER) == []


def test_the_cataract_sub_limit_and_the_co_pay_still_apply(make_claim) -> None:
    claim = make_claim(
        "senior", [("Surgeon fees", "45000"), ("Implants", "20000")], room=None, network=True,
        admission=FIRST_DAY, discharge=FIRST_DAY, diagnosis="Cataract", icd10="H25.9", age=70,
    )  # fmt: skip
    outcome = decide(adjudicate(claim), claim)
    assert (outcome.payable, outcome.claim_type) == (Decimal(24000), ClaimType.DAYCARE)
    assert outcome.reasons == (
        "Day-care claim: admitted and discharged on the same date (clause CR-001.1)",
        "Cataract sub-limit INR 30,000 (clause 4.3)",
        "Co-pay 20% (clause 6.1)",
    )


def test_a_waiting_period_still_rejects_and_the_reason_names_the_type_too(make_claim) -> None:
    listed = ClauseAnswer(Question.LISTED_CONDITION, True, "kidney stones")
    claim = one_day(make_claim, first_start=date(2026, 6, 1), diagnosis="Kidney stones",
                    procedure="Lithotripsy", answers={listed.question: listed},
                    says_day_care=True)  # fmt: skip
    outcome = decide(adjudicate(claim), claim)
    assert (outcome.decision, outcome.payable) == (Decision.REJECT, Decimal(0))
    assert outcome.claim_type is ClaimType.DAYCARE
    assert outcome.reasons == (
        "Specific waiting period: kidney stones within 24 months of cover (clause 3.2)",
        "Day-care claim: the discharge summary says so (clause CR-001.1)",
    )


@pytest.mark.parametrize(
    ("diagnosis", "procedure"),
    [
        ("Cataract", "Phacoemulsification with IOL"),
        ("End-stage renal disease", "Haemodialysis"),
        ("Carcinoma of breast", "Chemotherapy, cycle 3"),
        ("Renal calculus", "ESWL"),
        ("Chronic tonsillitis", None),
        ("Acid peptic disease", "Upper GI endoscopy"),
        ("Rectal bleeding", "Colonoscopic polypectomy"),
    ],
)
def test_the_treatments_the_policy_names_are_recognised(
    make_claim, diagnosis: str, procedure: str | None
) -> None:
    claim = one_day(make_claim, diagnosis=diagnosis, procedure=procedure)
    assert not any("day-care treatments" in text for text in findings(claim, FindingKind.NOTE))


def test_a_same_day_stay_for_something_else_is_day_care_and_the_officer_is_told(make_claim) -> None:
    claim = one_day(make_claim, diagnosis="Dengue fever", procedure="Medical management")
    result = adjudicate(claim)
    assert result.claim_type is ClaimType.DAYCARE
    assert decide(result, claim).decision is Decision.APPROVE  # a note asks for nothing
    (note,) = [n for n in findings(claim, FindingKind.NOTE) if "day-care" in n]
    assert note == (
        "the papers name none of the day-care treatments: cataract surgery, dialysis, "
        "chemotherapy, lithotripsy, tonsillectomy, endoscopic procedures"
    )


def test_every_claim_under_the_new_rules_says_its_type_and_no_older_one_does(make_claim) -> None:
    lines, room = [("Pharmacy", "9000")], None
    new = make_claim(lines=lines, room=room, admission=FIRST_DAY, discharge=date(2027, 1, 3),
                     network=True)  # fmt: skip
    assert decide(adjudicate(new), new).reasons == ("Inpatient claim", "Payable as per policy")
    old = make_claim(lines=lines, room=room)
    assert decide(adjudicate(old), old).reasons == ("Payable as per policy",)
