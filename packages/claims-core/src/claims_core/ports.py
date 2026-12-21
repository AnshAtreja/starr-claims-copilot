"""Interfaces the core needs from the outside world; claims_infra provides the adapters."""

from typing import Protocol

from claims_core.contract import DocType
from claims_core.ocr import OcrPage
from claims_core.readings import PageReading


class OcrEngine(Protocol):
    @property
    def engine(self) -> str: ...

    def read(self, image: bytes) -> OcrPage: ...


class PageReader(Protocol):
    """A vision model that reads page images. It copies text; code interprets it."""

    async def classify(self, page_id: str, image: bytes) -> DocType: ...

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading: ...
