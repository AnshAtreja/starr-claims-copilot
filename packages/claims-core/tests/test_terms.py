"""The shared wording table: every bill line in the claims pack, ICD codes and room types."""

import pytest

from claims_core.categories import LineCategory
from claims_core.policy import RuleBook
from claims_core.terms import icd_code

# Every distinct line description across the 60 claims in the pack (OCR and model readings).
PACK_LINES = {
    "Room rent": LineCategory.ROOM_RENT, "Nursing charges": LineCategory.NURSING,
    "Doctor visit charges": LineCategory.DOCTOR_VISITS, "Surgeon fees": LineCategory.SURGEON,
    "Anaesthetist fees": LineCategory.ANAESTHETIST, "OT charges": LineCategory.OT,
    "Pharmacy": LineCategory.PHARMACY, "Implants": LineCategory.IMPLANTS,
    "Consumables": LineCategory.CONSUMABLES, "Diagnostics": LineCategory.DIAGNOSTICS,
    "Admission kit": LineCategory.NON_PAYABLE, "Attendant charges": LineCategory.NON_PAYABLE,
    "Documentation charges": LineCategory.NON_PAYABLE, "Toiletries": LineCategory.NON_PAYABLE,
    "Diet charges for attendant": LineCategory.NON_PAYABLE, "Gloves": LineCategory.NON_PAYABLE,
    "Cosmetic charges": LineCategory.NON_PAYABLE, "Telephone charges": LineCategory.NON_PAYABLE,
}  # fmt: skip


@pytest.mark.parametrize(("description", "category"), PACK_LINES.items())
def test_every_line_in_the_pack_has_a_category(
    book: RuleBook, description: str, category: LineCategory
) -> None:
    entry = book.terms.bill_line(description)
    assert entry is not None
    assert entry.category is category


def test_specific_entries_win_over_general_ones(book: RuleBook) -> None:
    entry = book.terms.bill_line("Diet charges for attendant")
    assert entry is not None
    assert entry.item == "diet charges for attendant"


def test_the_table_does_not_guess_at_ocr_damage(book: RuleBook) -> None:
    assert book.terms.bill_line("mpfants") is None  # goes to the model task, then an officer


def test_icd_codes_are_cleaned_of_ocr_noise() -> None:
    assert icd_code("$52.5") == "S52.5"
    assert icd_code("N20. 0") == "N20.0"
    assert icd_code("AQ1.0") is None  # not a code: the description decides instead
    assert icd_code(None) is None


def test_conditions_match_by_wording_or_icd_code(book: RuleBook) -> None:
    conditions = book.terms.conditions
    assert conditions["cataract"].found_in(("Senile cataract",))
    assert conditions["cataract"].found_in((None,), "H25.9")
    assert conditions["kidney stones"].found_in(("Renal calculi",))
    assert not conditions["inguinal hernia"].found_in(("Inguinal lymphadenopathy",))


def test_rooms_eyes_and_accidents(book: RuleBook) -> None:
    terms = book.terms
    assert terms.is_icu("ICU")
    assert not terms.is_icu("Single room")
    assert terms.eyes("Bilateral cataract") == 2
    assert terms.eyes("Cataract right eye") == 1
    assert terms.accident_hints.found_in(("Fracture of radius",))
    assert terms.accident_hints.found_in((None,), "$52.5")
    assert not terms.accident_hints.found_in(("Dengue fever",), "A90")
