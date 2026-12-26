"""Structured-output schemas for page reading, built from the core's field list.

Building them from the list in `claims_core.fields` means the model and the OCR reader can never
disagree about which fields a document has. Every value is a string copied as printed; the core
parses it. `str | None` fields are required, so the model must say null rather than skip a field.
"""

from functools import cache
from typing import Any, Literal

from pydantic import BaseModel, Field, create_model

from claims_core.contract import DocType
from claims_core.fields import FieldSpec, Kind, asked_of_model

_KIND_HINTS = {
    Kind.DATE: "copied as printed, e.g. 2026-11-21 or 21/11/2026",
    Kind.AMOUNT: "copied as printed with its digit grouping, e.g. 1,08,000.00",
    Kind.INTEGER: "the number as printed",
    Kind.SEX: "as printed, e.g. M, F, Male or Female",
    Kind.CODE: "copied character by character",
    Kind.NAME: "as printed",
    Kind.TEXT: "as printed",
    Kind.DIAGNOSIS: "as printed, including any code in brackets",
}


class BillLine(BaseModel):
    description: str = Field(description="the charge as printed, e.g. 'Room rent'")
    amount: str = Field(description="its amount copied as printed, e.g. 1,08,000.00")


class PageClass(BaseModel):
    doc_type: Literal[
        "bill", "discharge_summary", "prescription", "id_card", "lab_report", "other"
    ] = Field(description="what kind of claim document this page is")


def _describe(spec: FieldSpec) -> str:
    what = spec.description or spec.name.replace("_", " ")
    return f"{what}; {_KIND_HINTS[spec.kind]}; null if not on the page"


@cache
def page_schema(doc_type: DocType) -> type[BaseModel]:
    fields: dict[str, Any] = {
        spec.name: (str | None, Field(description=_describe(spec)))
        for spec in asked_of_model(doc_type)
    }
    if doc_type is DocType.BILL:
        fields["line_items"] = (
            list[BillLine],
            Field(description="every charge line between the column header and the total, "
                  "in printed order; not the total itself"),
        )  # fmt: skip
    name = "".join(part.title() for part in doc_type.value.split("_")) + "Page"
    model: type[BaseModel] = create_model(name, **fields)
    return model
