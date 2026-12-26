"""What each document type says, field by field: the single list both readers fill.

The OCR reader finds a field by its printed labels; the vision model fills a schema with the
same field names, and is asked for one thing more (`asked_of_model`). Each field has a kind, which
decides how its text is normalised and when two readings of it agree.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from claims_core.contract import DocType
from claims_core.normalise import (
    clean_name,
    clean_text,
    code_key,
    parse_amount,
    parse_date,
    parse_int,
    parse_sex,
    similarity,
    split_diagnosis,
)


class Kind(StrEnum):
    TEXT = "text"
    NAME = "name"
    DATE = "date"
    AMOUNT = "amount"
    INTEGER = "integer"
    SEX = "sex"
    CODE = "code"  # policy, bill and IP numbers
    DIAGNOSIS = "diagnosis"  # text with an optional ICD-10 code in brackets


# One misread character gives another value that looks just as good.
NUMBERS = frozenset({Kind.AMOUNT, Kind.CODE, Kind.DATE, Kind.INTEGER})


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: Kind
    labels: tuple[str, ...] = ()  # regexes for the printed label; empty means the header row
    pick: str | None = None  # regex with one group, applied to the labelled text
    description: str = ""  # tells the vision model what to copy


def _f(
    name: str, kind: Kind, *labels: str, pick: str | None = None, description: str = ""
) -> FieldSpec:
    return FieldSpec(name, kind, labels, pick, description)


_ADMITTED = (r"date of admission", r"admission date", r"admitted(?: on)?", r"DOA")
_DISCHARGED = (r"date of discharge", r"discharge date", r"discharged(?: on)?", r"DOD")
_ROOM = r"room(?: type)?"

DOC_FIELDS: dict[DocType, tuple[FieldSpec, ...]] = {
    DocType.BILL: (
        _f("hospital", Kind.TEXT, description="hospital name at the top of the bill"),
        _f("bill_no", Kind.CODE, r"bill no", r"bill number", r"invoice no"),
        _f("bill_date", Kind.DATE, r"bill date", r"invoice date"),
        _f("patient_name", Kind.NAME, r"patient(?: name)?"),
        _f("age", Kind.INTEGER, r"age\s*/\s*sex", r"age", pick=r"(\d{1,3})"),
        _f("sex", Kind.SEX, r"age\s*/\s*sex", r"sex", r"gender"),
        _f("policy_number", Kind.CODE, r"policy no", r"policy number"),
        _f("admission_date", Kind.DATE, *_ADMITTED),
        _f("discharge_date", Kind.DATE, *_DISCHARGED),
        _f("room_type", Kind.TEXT, _ROOM, pick=r"^(.*?)\s*@", description="e.g. ICU"),
        _f("room_rate", Kind.AMOUNT, _ROOM, pick=r"@\s*(.*?)\s*(?:/|per)\s*day"),
        _f("room_days", Kind.INTEGER, _ROOM, pick=r"[x\u00d7*]\s*(\d+)"),
        _f("printed_total", Kind.AMOUNT, r"grand total", r"total", r"net amount"),
    ),
    DocType.DISCHARGE_SUMMARY: (
        _f("hospital", Kind.TEXT, description="hospital name at the top"),
        _f("patient_name", Kind.NAME, r"patient name", r"name"),
        _f("age", Kind.INTEGER, r"age", pick=r"(\d{1,3})"),
        _f("sex", Kind.SEX, r"sex", r"gender"),
        _f("ip_no", Kind.CODE, r"ip no", r"ip number", r"uhid"),
        _f("admission_date", Kind.DATE, *_ADMITTED),
        _f("discharge_date", Kind.DATE, *_DISCHARGED),
        _f("diagnosis", Kind.DIAGNOSIS, r"final diagnosis", r"diagnosis"),
        _f("procedure", Kind.TEXT, r"procedure"),
        _f("doctor", Kind.NAME, r"treating doctor", r"consultant"),
    ),
    DocType.PRESCRIPTION: (
        _f("doctor", Kind.TEXT, description="doctor name and degrees at the top"),
        _f("patient_name", Kind.NAME, r"patient name", r"name"),
        _f("date", Kind.DATE, r"date"),
    ),
    DocType.ID_CARD: (
        _f("member_name", Kind.NAME, r"member(?: name)?", r"name"),
        _f("policy_number", Kind.CODE, r"policy no", r"policy number"),
        _f("plan", Kind.TEXT, r"plan"),
        _f("dob", Kind.DATE, r"DOB", r"date of birth"),
        _f("sum_insured", Kind.AMOUNT, r"sum insured"),
    ),
    DocType.LAB_REPORT: (
        _f("lab", Kind.TEXT, description="laboratory name at the top"),
        _f("patient_name", Kind.NAME, r"patient(?: name)?", r"name"),
        _f("collected_date", Kind.DATE, r"collected(?: on)?", r"collection date"),
    ),
    DocType.OTHER: (),
}

# Not among the fields above: OCR has no label to find it by, so code looks for the words in all
# that OCR read (day_care.py). Only the vision model has to be asked.
DAY_CARE = _f(
    "day_care",
    Kind.TEXT,
    description='the words "day care" (also "day-care" or "daycare"), if they are written anywhere '
    'on the page, for example after "Type of admission"; never concluded from the dates or the '
    "treatment",
)


def asked_of_model(doc_type: DocType) -> tuple[FieldSpec, ...]:
    """What the vision model copies from a page of this type."""
    extra = (DAY_CARE,) if doc_type is DocType.DISCHARGE_SUMMARY else ()
    return DOC_FIELDS[doc_type] + extra


def canonical(kind: Kind, raw: str) -> str | None:
    """The value in a fixed form (ISO dates, plain decimals), or None if the text has none."""
    parsers: dict[Kind, Callable[[str], object]] = {
        Kind.TEXT: clean_text,
        Kind.NAME: clean_name,
        Kind.DATE: parse_date,
        Kind.AMOUNT: parse_amount,
        Kind.INTEGER: parse_int,
        Kind.SEX: parse_sex,
        Kind.CODE: code_key,
        Kind.DIAGNOSIS: clean_text,
    }
    value = parsers[kind](raw)
    if value is None or value == "":
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


def same_value(kind: Kind, a: str, b: str) -> bool:
    """Whether two canonical values say the same thing (tolerating OCR noise in free text)."""
    if kind is Kind.AMOUNT:
        return parse_amount(a) == parse_amount(b)
    if kind in (Kind.NAME, Kind.TEXT):
        return similarity(a, b) >= 0.9
    if kind is Kind.DIAGNOSIS:
        return similarity(split_diagnosis(a)[0], split_diagnosis(b)[0]) >= 0.9
    return a == b
