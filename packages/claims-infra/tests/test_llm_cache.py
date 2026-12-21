from dataclasses import replace

from pydantic import BaseModel

from claims_infra.llm.cache import cache_key
from claims_infra.llm.types import ImagePart, LlmRequest, LlmTask, ModelRef, TextPart


class PageType(BaseModel):
    doc_type: str


class PageTypeV2(BaseModel):
    doc_type: str
    confidence: float


LUNA = ModelRef("openai", "gpt-6-luna")
REQUEST = LlmRequest(
    task=LlmTask.EXTRACT_PAGE,
    prompt_version="bill-v1",
    instructions="Read the bill.",
    parts=(ImagePart(data=b"CLM003 bill page", media_type="image/png"), TextPart("page 2 of 5")),
)


def test_an_identical_call_has_the_same_key() -> None:
    assert cache_key(LUNA, REQUEST, PageType) == cache_key(LUNA, replace(REQUEST), PageType)


def test_anything_that_can_change_the_answer_changes_the_key() -> None:
    other_page = (ImagePart(data=b"CLM003 another page", media_type="image/png"),)
    variants = [
        cache_key(ModelRef("gemini", "gemini-3.8-flash"), REQUEST, PageType),
        cache_key(LUNA, replace(REQUEST, prompt_version="bill-v2"), PageType),
        cache_key(LUNA, replace(REQUEST, instructions="Read the bill carefully."), PageType),
        cache_key(LUNA, replace(REQUEST, parts=other_page), PageType),
        cache_key(LUNA, REQUEST, PageTypeV2),
    ]
    assert cache_key(LUNA, REQUEST, PageType) not in variants
    assert len(set(variants)) == len(variants)
