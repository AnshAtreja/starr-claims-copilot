"""The reader for pages in Hindi, against a scripted provider: prompt, schema, places."""

import asyncio
import json
from decimal import Decimal
from io import BytesIO
from typing import Any

import pytest
from PIL import Image

from claims_core.contract import DocType
from claims_core.fields import DOC_FIELDS
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.ocr import Box
from claims_infra.extraction.hindi import LlmHindiReader, hindi_schema
from claims_infra.extraction.prompts import DATA_RULE
from claims_infra.llm.cache import InMemoryReplyCache
from claims_infra.llm.gateway import LlmGateway
from claims_infra.llm.pricing import Price, PriceTable
from claims_infra.llm.providers.fake import FakeProvider
from claims_infra.llm.providers.gemini import gemini_schema
from claims_infra.llm.residency import ResidencyGuard
from claims_infra.llm.routing import Route, RouteTable
from claims_infra.llm.types import LlmTask, Reply, Usage
from claims_infra.settings import LlmCacheMode


def read(doc_type: DocType, payload: dict[str, Any]) -> tuple[HindiPage, FakeProvider]:
    """A page 2,000 pixels wide and 1,000 high, answered with `payload`; the rest is null."""
    provider = FakeProvider("fake", "in", [Reply(json.dumps(payload), Usage(1_500, 300))])
    gateway = LlmGateway(
        routes=RouteTable({task: Route.parse("fake:reader") for task in LlmTask}),
        providers={"fake": provider},
        prices=PriceTable("test", {"fake:reader": Price(Decimal(1), Decimal(0), Decimal(2))}),
        guard=ResidencyGuard(frozenset({"in"})),
        cache=InMemoryReplyCache(),
        cache_mode=LlmCacheMode.OFF,
        timeout_s=5,
    )
    buffer = BytesIO()
    Image.new("RGB", (2_000, 1_000), "white").save(buffer, format="PNG")
    page = asyncio.run(LlmHindiReader(gateway).read("p1", buffer.getvalue(), doc_type))
    return page, provider


def bill(**given: Any) -> dict[str, Any]:
    names = [spec.name for spec in DOC_FIELDS[DocType.BILL]]
    return {"lines": [], "charges": [], **dict.fromkeys(names), **given}


@pytest.mark.parametrize("doc_type", list(DocType))
def test_the_schema_has_the_page_first_and_then_every_field(doc_type: DocType) -> None:
    schema = hindi_schema(doc_type).model_json_schema()
    names = [spec.name for spec in DOC_FIELDS[doc_type]]
    expected = ["lines", *names, *(["charges"] if doc_type is DocType.BILL else [])]
    assert list(schema["properties"]) == expected
    assert set(schema["required"]) == set(expected)  # null, never silently skipped
    gemini_schema(hindi_schema(doc_type))  # raises if Gemini could not take it


def test_words_come_with_their_english_and_numbers_as_they_stand() -> None:
    page, _ = read(DocType.BILL, bill(
        patient_name={"text": " सुनील जोशी", "english": "Sunil Joshi"},
        admission_date="१२ नवंबर २०२६", bill_no="",
        charges=[{"text": "दवाइयाँ", "english": "Medicines", "amount": "४,५००/-"},
                 {"text": " ", "english": "", "amount": "1"}],
    ))  # fmt: skip
    assert page.fields == {
        "patient_name": Written("सुनील जोशी", "Sunil Joshi"),
        "admission_date": Written("१२ नवंबर २०२६"),
    }
    assert page.charges == (Charge(Written("दवाइयाँ", "Medicines"), "४,५००/-"),)


def test_a_line_has_its_place_on_the_page_in_pixels() -> None:
    line = {"text": "दवाइयाँ 4,500", "english": "Medicines 4,500", "box_2d": [100, 250, 150, 900]}
    page, _ = read(DocType.BILL, bill(lines=[line]))
    assert page.lines[0].box == Box(500, 100, 1_800, 150)


@pytest.mark.parametrize("corners", [[], [1, 2, 3], [100, 0, 50, 9], [0, 0, 10, 1_400]])
def test_a_place_that_is_none_is_left_out(corners: list[int]) -> None:
    line = {"text": "दवाइयाँ", "english": "Medicines", "box_2d": corners}
    page, _ = read(DocType.BILL, bill(lines=[line]))
    assert page.lines[0].box is None


def test_the_page_is_data_and_never_part_of_the_instructions() -> None:
    _, provider = read(DocType.BILL, bill())
    ((_, request),) = provider.calls
    assert request.task is LlmTask.READ_HINDI
    assert DATA_RULE in request.instructions
    assert "{" not in request.instructions
    assert "hospital final bill" in request.instructions
    assert len(request.parts) == 1
