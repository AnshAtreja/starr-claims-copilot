from datetime import date
from decimal import Decimal

import pytest

from claims_core.normalise import (
    clean_name,
    code_key,
    name_key,
    parse_amount,
    parse_date,
    parse_sex,
    split_diagnosis,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rs 1,08,000.00", Decimal("108000.00")),
        ("108,000.00", Decimal("108000.00")),
        ("Rs: 6,000", Decimal("6000")),
        ("12, 000. 00", Decimal("12000.00")),
        ("no amount", None),
    ],
)
def test_parse_amount(text: str, expected: Decimal | None) -> None:
    assert parse_amount(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-11-21", date(2026, 11, 21)),
        ("Date: 21/11/2026", date(2026, 11, 21)),
        ("21 Nov 2026", date(2026, 11, 21)),
        ("2026-79.74", None),  # garbled handwriting is not a date
        ("31/02/2026", None),
    ],
)
def test_parse_date(text: str, expected: date | None) -> None:
    assert parse_date(text) == expected


def test_clean_name_fixes_ocr_l_for_capital_i_and_edge_noise() -> None:
    assert clean_name("| Ravi lnamdar") == "Ravi Inamdar"
    assert clean_name(": Nisha Karve|") == "Nisha Karve"
    assert clean_name("Kiran Bhosale") == "Kiran Bhosale"


def test_name_key_ignores_case_and_punctuation() -> None:
    assert name_key("Dr. A. Mehta") == name_key("dr a mehta")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Dengue fever (A90)", ("Dengue fever", "A90")),
        ("Typhoid fever ({A01.0)", ("Typhoid fever", "A01.0")),
        ("Cataract", ("Cataract", None)),
    ],
)
def test_split_diagnosis(text: str, expected: tuple[str, str | None]) -> None:
    assert split_diagnosis(text) == expected


def test_parse_sex() -> None:
    assert parse_sex("50/M") == "M"
    assert parse_sex("Female") == "F"
    assert parse_sex("unknown") is None


def test_code_key_fixes_dollar_for_s_and_letter_o_between_digits() -> None:
    assert code_key("$TH2409318") == "STH2409318"
    assert code_key("STH24O9318") == "STH2409318"
    assert code_key("APO/2026/31199") == "APO/2026/31199"
