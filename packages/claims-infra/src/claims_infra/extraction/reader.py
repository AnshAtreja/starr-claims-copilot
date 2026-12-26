"""Reads pages with a vision model through the LLM gateway (implements claims_core PageReader).

Code names a task, never a model: classify_page, extract_page and reread_page each have their own
route in settings (ADR-0008). The model copies text; claims_core parses and checks it.
"""

from claims_core.contract import DocType
from claims_core.readings import PageReading, reading_from_text
from claims_infra.documents.render import to_jpeg
from claims_infra.extraction import prompts
from claims_infra.extraction.schemas import PageClass, page_schema
from claims_infra.llm.gateway import LlmGateway
from claims_infra.llm.types import Effort, ImagePart, LlmRequest, LlmTask


class LlmPageReader:
    def __init__(self, gateway: LlmGateway) -> None:
        self._gateway = gateway

    async def classify(self, page_id: str, image: bytes) -> DocType:
        request = LlmRequest(
            task=LlmTask.CLASSIFY_PAGE,
            prompt_version=prompts.CLASSIFY_VERSION,
            instructions=prompts.CLASSIFY,
            parts=(ImagePart(to_jpeg(image), "image/jpeg"),),
            max_output_tokens=1024,
        )
        result = await self._gateway.run(request, PageClass)
        return DocType(result.output.doc_type)

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading:
        """`reread` sends the page to the stronger reread_page route, with more reasoning."""
        request = LlmRequest(
            task=LlmTask.REREAD_PAGE if reread else LlmTask.EXTRACT_PAGE,
            prompt_version=prompts.EXTRACT_VERSIONS[doc_type],
            instructions=prompts.extract_instructions(doc_type),
            parts=(ImagePart(to_jpeg(image), "image/jpeg"),),
            max_output_tokens=8192,
            effort=Effort.MEDIUM if reread else Effort.LOW,
        )
        result = await self._gateway.run(request, page_schema(doc_type))
        data = result.output.model_dump()
        items = tuple(
            (str(line["description"]), str(line["amount"])) for line in data.pop("line_items", [])
        )
        fields = {key: value if isinstance(value, str) else None for key, value in data.items()}
        return reading_from_text(page_id, doc_type, fields, items)
