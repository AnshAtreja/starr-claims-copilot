"""Tesseract OCR with word boxes (ARCHITECTURE section 5, stage 3). Runs locally: no data leaves."""

from io import BytesIO

import pytesseract
from PIL import Image

from claims_core.ocr import Box, OcrPage, OcrWord
from claims_infra.errors import DocumentError


class TesseractOcr:
    def __init__(self, lang: str = "eng", psm: int = 3) -> None:
        self._lang = lang
        self._psm = psm  # 3: fully automatic page segmentation
        try:
            version = pytesseract.get_tesseract_version()
        except pytesseract.TesseractNotFoundError as exc:
            raise DocumentError("tesseract is not installed (brew install tesseract)") from exc
        self._engine = f"tesseract-{version}-{lang}-psm{psm}"

    @property
    def engine(self) -> str:
        return self._engine

    def read(self, image: bytes) -> OcrPage:
        """Words with confidence above zero; Tesseract's -1 marks layout rows, not words."""
        with Image.open(BytesIO(image)) as page:
            data = pytesseract.image_to_data(
                page,
                lang=self._lang,
                config=f"--psm {self._psm}",
                output_type=pytesseract.Output.DICT,
            )
            width, height = page.size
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
