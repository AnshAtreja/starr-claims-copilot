"""Another person's name or age on a document is flagged; a misread or shortened one is not."""

import pytest

from claims_core.contract import DocType, FraudFlag
from claims_core.fraud import name_age_mismatch

CARD = {"member_name": "Nisha Karve", "dob": "1975-05-01"}
STAY = {"admission_date": "2026-11-21"}  # she is 51


def bill(read, name="Nisha Karve", age="51"):
    return read(DocType.BILL, STAY | {"patient_name": name, "age": age})


def summary(read, name="Nisha Karve", age="51"):
    return read(DocType.DISCHARGE_SUMMARY, STAY | {"patient_name": name, "age": age})


def reasons(case) -> list[str]:
    signals = list(name_age_mismatch.detect(case))
    assert all(s.code is FraudFlag.NAME_AGE_MISMATCH for s in signals)
    return [s.reason for s in signals]


def test_another_person_on_the_summary_shows_both_documents(read, make_case) -> None:
    case = make_case(bill(read), summary(read, "Nisha Inamdar", "37"), read(DocType.ID_CARD, CARD))
    name, age = name_age_mismatch.detect(case)
    assert [(e.page_id, e.field) for e in name.evidence] == [
        ("id_card#1", "member_name"), ("discharge_summary#1", "patient_name"),
    ]  # fmt: skip
    assert [(e.label, e.value) for e in age.evidence] == [
        ("age on the bill", "51"), ("age on the discharge summary", "37"),
        ("age from the ID card's date of birth", "51"),
    ]  # fmt: skip
    text = name.reason + age.reason  # shown in lists and results, so no names in it
    assert "Nisha" not in text


@pytest.mark.parametrize(
    "name",
    ["Nlsha Karve", "NISHA KARVE", "Karve Nisha", "Mrs. Nisha Karve", "N. Karve", "Nisha",
     "Nisha Ravi Karve", ("Ravi Inamdar", "Nisha Karve")],
)  # fmt: skip
def test_the_same_person_written_or_misread_differently(read, make_case, name) -> None:
    case = make_case(bill(read), summary(read, name), read(DocType.ID_CARD, CARD))
    assert reasons(case) == []


def test_without_an_id_card_the_name_on_most_documents_counts(read, make_case) -> None:
    lab = read(DocType.LAB_REPORT, {"patient_name": "Nisha Karve"})
    case = make_case(bill(read), summary(read, "Ravi Inamdar"), lab)
    (signal,) = name_age_mismatch.detect(case)
    assert [e.label for e in signal.evidence] == [
        "name on most documents", "name on the discharge summary",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("age", "flagged"),
    [
        ("37", True),
        ("52", False),  # some hospitals print this year minus the birth year
        (("37", None), False),  # one reader only
        (("37", "51"), False),  # the other reader saw the right age
        (("37", "38"), True),  # neither reader's age fits
    ],
)
def test_an_age_counts_only_when_no_reading_of_it_fits(read, make_case, age, flagged) -> None:
    case = make_case(bill(read), summary(read, age=age), read(DocType.ID_CARD, CARD))
    assert reasons(case) == (["Patient age differs between documents"] if flagged else [])


def test_the_date_of_birth_alone_can_contradict_the_documents(read, make_case) -> None:
    card = read(DocType.ID_CARD, CARD | {"dob": "1965-05-01"})
    assert reasons(make_case(summary(read), card)) == ["Patient age differs between documents"]
    unsure = read(DocType.ID_CARD, CARD | {"dob": ("1965-05-01", None)})
    assert reasons(make_case(summary(read), unsure)) == []
