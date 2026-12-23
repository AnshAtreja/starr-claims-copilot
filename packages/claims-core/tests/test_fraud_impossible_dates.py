"""Dates in an impossible order are flagged only when a misread cannot explain them."""

from claims_core.checks import ProblemCode
from claims_core.contract import DocType, FraudFlag
from claims_core.fraud import impossible_dates

ADMITTED_16_LEFT_14 = {"admission_date": "2026-10-16", "discharge_date": "2026-10-14"}
ONE_READER = {name: (text, None) for name, text in ADMITTED_16_LEFT_14.items()}
STAY = {"admission_date": "2026-10-16", "discharge_date": "2026-10-20"}


def test_two_documents_with_the_same_impossible_dates_need_only_one_reader(read, make_case) -> None:
    case = make_case(read(DocType.BILL, ONE_READER), read(DocType.DISCHARGE_SUMMARY, ONE_READER))
    (signal,) = impossible_dates.detect(case)
    assert signal.code is FraudFlag.IMPOSSIBLE_DATES
    assert signal.reason == "Discharge date before admission date on documents"  # as in gold CLM016
    assert [(e.page_id, e.field) for e in signal.evidence] == [
        ("bill#1", "admission_date"), ("bill#1", "discharge_date"),
        ("discharge_summary#1", "admission_date"), ("discharge_summary#1", "discharge_date"),
    ]  # fmt: skip
    assert signal.evidence[3].label == "discharge date on the discharge summary"


def test_one_document_needs_both_readers(read, make_case) -> None:
    both = make_case(read(DocType.DISCHARGE_SUMMARY, ADMITTED_16_LEFT_14))
    assert len(list(impossible_dates.detect(both))) == 1
    one = make_case(read(DocType.DISCHARGE_SUMMARY, ONE_READER))
    assert list(impossible_dates.detect(one)) == []


def test_one_wrong_date_is_reported_once(read, make_case) -> None:
    # CLM016: the bill is dated on the discharge day, so it also precedes the admission
    case = make_case(read(DocType.BILL, ADMITTED_16_LEFT_14 | {"bill_date": "2026-10-14"}))
    (signal,) = impossible_dates.detect(case)
    assert signal.reason == "Discharge date before admission date on documents"


def test_no_flag_if_either_readers_dates_could_be_right(read, make_case) -> None:
    dates = {"admission_date": "2026-10-16", "discharge_date": ("2026-10-14", "2026-10-19")}
    case = make_case(read(DocType.DISCHARGE_SUMMARY, dates))
    assert list(impossible_dates.detect(case)) == []
    problems = {p.code for p in case.facts.problems}  # an officer still sees the claim
    assert ProblemCode.DISCHARGE_BEFORE_ADMISSION in problems


def test_a_bill_dated_before_the_admission(read, make_case) -> None:
    case = make_case(read(DocType.BILL, STAY | {"bill_date": "2026-10-09"}))
    (signal,) = impossible_dates.detect(case)
    assert signal.reason == "Bill dated before the admission"


def test_care_before_and_after_the_stay_is_normal(read, make_case) -> None:
    case = make_case(
        read(DocType.BILL, STAY | {"bill_date": "2026-10-20"}),
        read(DocType.LAB_REPORT, {"collected_date": "2026-10-09"}),
        read(DocType.PRESCRIPTION, {"date": "2026-10-28"}),
    )
    assert list(impossible_dates.detect(case)) == []
