from claims_core.classify import classify_text
from claims_core.contract import DocType


def test_a_bill_is_classified_by_rules_with_evidence() -> None:
    result = classify_text("Apollo\nFINAL BILL / INVOICE\nBill No: X\nParticulars Amount\nTOTAL")
    assert result.doc_type is DocType.BILL
    assert result.confident
    assert "FINAL BILL" in result.evidence


def test_a_weak_page_is_left_to_the_model() -> None:
    result = classify_text("Rx Tob g-1% 5d")  # garbled handwriting: one weak cue
    assert not result.confident


def test_a_blank_page_is_other() -> None:
    assert classify_text("").doc_type is DocType.OTHER
