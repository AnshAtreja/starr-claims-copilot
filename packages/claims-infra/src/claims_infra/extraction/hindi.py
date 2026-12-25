"""Reads a page in Hindi with a vision model (implements claims_core HindiReader, ADR-0017).

The model copies the page as it stands and says what each text is in English. It decides nothing:
claims_core.hindi compares its copy with the first reader's, and its English with our own word list.
"""

from collections.abc import Mapping
from functools import cache
from io import BytesIO
from typing import Any

from PIL import Image
from pydantic import BaseModel, Field, create_model

from claims_core.contract import DocType
from claims_core.fields import DOC_FIELDS, FieldSpec, Kind
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.hindi.translate import IN_WORDS
from claims_core.normalise import clean_text
from claims_core.ocr import Box
from claims_core.readings import WrittenLine
from claims_infra.documents.render import to_jpeg
from claims_infra.extraction.prompts import DATA_RULE, DOC_NAMES
from claims_infra.llm.gateway import LlmGateway
from claims_infra.llm.types import ImagePart, LlmRequest, LlmTask

# Bump it on any change of the instructions or the schema: it is part of the cache key.
HINDI_VERSION = "hindi-v1"

_RULES = """\
You read one page of an Indian health-insurance claim: a {page}. It is in Hindi, often written by \
hand, with some English words and numbers.

Copy each text exactly as it stands on the page:
- Hindi in Hindi letters and English in Latin letters, with the digits, spelling and punctuation \
of the page. Do not convert, calculate, complete or correct anything.
- For handwriting, copy your best reading of it. Use null for a field that is not on the page or \
that you cannot read.

Beside each text give its English:
- The plain meaning, as short as the text itself. Numbers, dates, amounts and codes stay the same, \
in the digits 0 to 9. What is in English already stays as it is.
- Spell the names of people, hospitals, places and medicines in Latin letters and do not translate \
them: "कविता नायर" is "Kavita Nair", "सरस्वती नेत्र चिकित्सालय" is "Saraswati Netra Chikitsalaya".
- Add nothing that is not written there: no explanation, no guess, no code.

First copy the whole page line by line, from top to bottom, with the place of each line. Then give \
the fields.{bill}
{data}"""

_BILL = (
    " List every charge line with its amount in the order of the page. Copy the total as it is, "
    "even if the lines do not add up to it."
)

_HINTS = {
    Kind.DATE: "copied as it stands, e.g. 11/3/26 or ११ मार्च २०२६",
    Kind.AMOUNT: "copied with its digits as they stand, e.g. 7,240/- or ७,२४०",
    Kind.INTEGER: "the number as it stands",
    Kind.SEX: "as it stands, e.g. पुरुष or महिला",
    Kind.CODE: "copied character by character",
}


class PageLine(BaseModel):
    text: str = Field(description="the line, copied as it stands")
    english: str = Field(description="the same in English")
    box_2d: list[int] = Field(
        description="where the line is: [top, left, bottom, right], each from 0 to 1000"
    )


class Words(BaseModel):
    text: str = Field(description="copied as it stands")
    english: str = Field(description="the same in English; names spelled in Latin letters")


class BillLine(BaseModel):
    text: str = Field(description="the charge, copied as it stands, e.g. एम्बुलेंस")
    english: str = Field(description="the same in English, e.g. Ambulance")
    amount: str = Field(description="its amount, copied as it stands")


class LlmHindiReader:
    def __init__(self, gateway: LlmGateway) -> None:
        self._gateway = gateway

    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage:
        bill = _BILL if doc_type is DocType.BILL else ""
        request = LlmRequest(
            task=LlmTask.READ_HINDI,
            prompt_version=HINDI_VERSION,
            instructions=_RULES.format(page=DOC_NAMES[doc_type], bill=bill, data=DATA_RULE),
            parts=(ImagePart(to_jpeg(image), "image/jpeg"),),
            max_output_tokens=16_384,
        )
        result = await self._gateway.run(request, hindi_schema(doc_type))
        with Image.open(BytesIO(image)) as page:
            return _page(result.output.model_dump(), *page.size)


@cache
def hindi_schema(doc_type: DocType) -> type[BaseModel]:
    """The whole page first, so that the fields come from a page that has been read."""
    fields: dict[str, Any] = {
        "lines": (list[PageLine], Field(description="every line of the page, top to bottom"))
    }
    for spec in DOC_FIELDS[doc_type]:
        kind = Words if spec.kind in IN_WORDS else str
        fields[spec.name] = (kind | None, Field(description=_describe(spec)))
    if doc_type is DocType.BILL:
        fields["charges"] = (
            list[BillLine],
            Field(description="every charge line, in the order of the page; not the total"),
        )
    name = "Hindi" + "".join(part.title() for part in doc_type.value.split("_"))
    model: type[BaseModel] = create_model(name, **fields)
    return model


def _describe(spec: FieldSpec) -> str:
    what = spec.description or spec.name.replace("_", " ")
    hint = _HINTS.get(spec.kind)
    return f"{what}{f'; {hint}' if hint else ''}; null if not on the page"


def _page(data: dict[str, Any], width: int, height: int) -> HindiPage:
    lines = tuple(
        WrittenLine(clean_text(line["text"]), clean_text(line["english"]),
                    _box(line["box_2d"], width, height))
        for line in data.pop("lines") if clean_text(line["text"])
    )  # fmt: skip
    charges = tuple(
        Charge(_written(line), line["amount"])
        for line in data.pop("charges", ()) if clean_text(line["text"])
    )  # fmt: skip
    fields = {
        name: _written(value) if isinstance(value, Mapping) else Written(clean_text(value))
        for name, value in data.items() if value is not None
    }  # fmt: skip
    return HindiPage({n: w for n, w in fields.items() if w.text}, charges, lines)


def _written(value: Mapping[str, Any]) -> Written:
    return Written(clean_text(value["text"]), clean_text(value["english"]) or None)


def _box(corners: list[int], width: int, height: int) -> Box | None:
    """Gemini counts from 0 to 1000 along each side, top before left. None if it makes no box."""
    if len(corners) != 4 or not all(0 <= c <= 1000 for c in corners):
        return None
    top, left, bottom, right = corners
    if top >= bottom or left >= right:
        return None
    return Box(
        left * width // 1000, top * height // 1000, right * width // 1000, bottom * height // 1000
    )
