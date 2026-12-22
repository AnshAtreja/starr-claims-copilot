from collections.abc import Callable

from claims_core.ocr import OcrPage, page_slope

type PageBuilder = Callable[..., OcrPage]


def test_two_column_card_rows_join_label_and_value(make_page: PageBuilder) -> None:
    page = make_page(["Member: || Asha Bhide", "Policy No: || STH2407160"])
    assert [row.text for row in page.rows] == ["Member: Asha Bhide", "Policy No: STH2407160"]


def test_tilted_page_keeps_each_label_with_its_value(make_page: PageBuilder) -> None:
    rows = ["Date of discharge: 2026-10-07", "Diagnosis: || Pneumonia (J18.9)", "Procedure: x"]
    page = make_page(rows, slope=-0.05)  # the right-hand column rides 35 px higher than the label
    assert abs(page_slope(page.words) - -0.05) < 0.01
    assert [row.text for row in page.rows] == [
        "Date of discharge: 2026-10-07",
        "Diagnosis: Pneumonia (J18.9)",
        "Procedure: x",
    ]
