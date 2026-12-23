"""Tesseract OCR with word boxes (ARCHITECTURE section 5, stage 3). Runs locally: no data leaves."""

from io import BytesIO
from typing import Any

import pytesseract
import structlog
from PIL import Image

from claims_core.ocr import Box, OcrPage, OcrWord
from claims_infra.errors import DocumentError

log = structlog.get_logger()


class TesseractOcr:
    def __init__(self, lang: str = "eng", psm: int = 3, limit_s: float = 60.0) -> None:
        self._lang = lang
        self._psm = psm  # 3: fully automatic page segmentation
        self._limit_s = limit_s  # a page takes about a second
        try:
            version = pytesseract.get_tesseract_version()
        except pytesseract.TesseractNotFoundError as exc:
            raise DocumentError("tesseract is not installed (brew install tesseract)") from exc
        self._engine = f"tesseract-{version}-{lang}-psm{psm}"

    @property
    def engine(self) -> str:
        return self._engine

    def read(self, image: bytes) -> OcrPage:
        """Words with confidence above zero; Tesseract's -1 marks layout rows, not words. A page
        that takes too long has none, so what a model reads on it goes to an officer as unsure."""
        with Image.open(BytesIO(image)) as page:
            width, height = page.size
            data = self._data(page)
        if data is None:
            return OcrPage(width, height, (), self._engine)
        words: list[OcrWord] = []
        lines: dict[tuple[int, int, int], int] = {}
        for i, text in enumerate(data["text"]):
            confidence = float(data["conf"][i])
            if not text.strip() or confidence < 0:
                continue
            left, top = int(data["left"][i]), int(data["top"][i])
            box = Box(left, top, left + int(data["width"][i]), top + int(data["height"][i]))
            key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            line = lines.setdefault(key, len(lines))
            words.append(OcrWord(text.strip(), confidence / 100, box, line))
        return OcrPage(width, height, tuple(words), self._engine)

    def _data(self, page: Image.Image) -> dict[str, Any] | None:
        try:
            data: dict[str, Any] = pytesseract.image_to_data(
                page,
                lang=self._lang,
                config=f"--psm {self._psm}",
                output_type=pytesseract.Output.DICT,
                timeout=self._limit_s,
            )
        except RuntimeError as exc:  # pytesseract kills Tesseract, then says so with this
            if "timeout" not in str(exc):
                raise
            log.warning("ocr_gave_up", limit_s=self._limit_s)
            return None
        return data
