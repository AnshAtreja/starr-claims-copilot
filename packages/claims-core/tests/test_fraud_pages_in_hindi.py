"""Numbers on a page in Hindi are evidence only if two readers read all of them alike (ADR-0017).

Both are models. On a page that is hard to read they make the same mistakes, and a patient must not
be accused because of one. OCR makes other mistakes than a model, so in English nothing changes.
"""

import pytest

from claims_core.checks import ProblemCode
from claims_core.contract import DocType, FraudFlag
from claims_core.fraud import detect

HINDI, ENGLISH = "आशा किडनी सेंटर", "Asha Kidney Centre"
CARD = {"member_name": "Baldev Singh Gill", "dob": "1966-10-25"}
STAY = {"admission_date": "2027-01-19", "discharge_date": "2027-01-19"}
LINES = [("Medicines", "3,700"), ("Consumables", "6,500")]
WRONG = {
    # On a bad photo of HI-7 both models read the 19 as a 14, on the bill three times.
    FraudFlag.IMPOSSIBLE_DATES: {**STAY, "discharge_date": "2027-01-14"},
    FraudFlag.TOTAL_MISMATCH: {**STAY, "printed_total": "70,200"},
    FraudFlag.NAME_AGE_MISMATCH: {**STAY, "age": "66"},
}
STILL_A_QUESTION = {
    FraudFlag.IMPOSSIBLE_DATES: {ProblemCode.DISCHARGE_BEFORE_ADMISSION},
    FraudFlag.TOTAL_MISMATCH: {ProblemCode.LINES_DIFFER_FROM_TOTAL},
}


@pytest.mark.parametrize("flag", WRONG)
@pytest.mark.parametrize(
    ("hospital", "bill_no", "accused"),
    [
        (HINDI, "64", True),
        (HINDI, ("64", "84"), False),
        (HINDI, ("64", None), False),  # the other reader saw none, or something that is no number
        (ENGLISH, ("64", "84"), True),
    ],
)
def test_one_number_in_dispute_and_none_accuses(
    read, make_case, flag, hospital, bill_no, accused
) -> None:
    says = {"hospital": hospital, "bill_no": bill_no, **WRONG[flag]}
    case = make_case(read(DocType.BILL, says, LINES), read(DocType.ID_CARD, CARD))
    assert [signal.code for signal in detect(case)] == ([flag] if accused else [])
    assert STILL_A_QUESTION.get(flag, set()) <= {problem.code for problem in case.facts.problems}


@pytest.mark.parametrize(("ip_no", "accused"), [("IP 2", True), (("IP 2", "IP 7"), False)])
def test_an_admission_date_in_doubt_makes_nobody_older(read, make_case, ip_no, accused) -> None:
    """The bill's age is right. The one worked out from the ID card needs the admission date."""
    says = {"hospital": HINDI, "ip_no": ip_no, "admission_date": "2067-01-19"}
    bill, card = read(DocType.BILL, {"age": "60"}, LINES), read(DocType.ID_CARD, CARD)
    case = make_case(bill, read(DocType.DISCHARGE_SUMMARY, says), card)
    assert bool(detect(case)) is accused
