"""Claim files to page images at a fixed resolution (ARCHITECTURE section 5, stage 2).

Every page, whether it came from a scanned PDF or a phone photo, becomes one upright PNG. The
same file always renders to the same bytes, so the page hash is a stable key for OCR and model
calls (a retry or a re-run never pays twice).
"""

import hashlib
import threading
from dataclasses import dataclass
from io import BytesIO

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageOps

from claims_infra.documents.deskew import deskew
from claims_infra.errors import DocumentError, FileProblem

RENDER_DPI = 200  # A4 at 200 DPI is 1654 x 2339 px: sharp enough for OCR, cheap for models
MAX_SIDE_PX = 2400  # phone photos are scaled down to this, so they cost the same as a scan
MAX_PAGES_PER_FILE = 60
Image.MAX_IMAGE_PIXELS = 60_000_000  # refuse decompression bombs

# PDFium is not thread-safe: two threads inside it at once crash the process (seen as SIGSEGV).
# Drawing a page is fast, so it is serialised; the slow steps (deskew, OCR) still run in parallel.
PDFIUM_LOCK = threading.Lock()

MEDIA_TYPES = {b"%PDF": "application/pdf", b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png"}


@dataclass(frozen=True)
class RenderedPage:
    index: int  # page number within its file, from 0
    png: bytes
    width: int
    height: int
    sha256: str


def sniff_media_type(data: bytes) -> str | None:
    """The file type from its first bytes; the file name and declared type are not trusted."""
    return next((kind for magic, kind in MEDIA_TYPES.items() if data.startswith(magic)), None)


def render_file(data: bytes) -> list[RenderedPage]:
    media_type = sniff_media_type(data)
    if media_type == "application/pdf":
        return _pdf_pages(data)
    if media_type is not None:
        return [_page(0, _photo(data))]
    raise DocumentError("neither a PDF nor a JPEG or PNG image", FileProblem.WRONG_TYPE)


def _pdf_pages(data: bytes) -> list[RenderedPage]:
    """Each page is finished before the next is drawn. Drawn, a page takes 14 MB of memory, and
    finished about one. With all of them drawn first, forty pages needed more than a worker has."""
    with PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            locked = exc.err_code == pdfium_c.FPDF_ERR_PASSWORD
            problem = FileProblem.LOCKED if locked else FileProblem.DAMAGED
            raise DocumentError(f"unreadable PDF: {exc}", problem) from exc
        count = len(pdf)
    try:
        if count > MAX_PAGES_PER_FILE:
            message = f"PDF has {count} pages; the limit is {MAX_PAGES_PER_FILE}"
            raise DocumentError(message, FileProblem.TOO_LONG)
        return [_page(index, _fit(_draw(pdf, index))) for index in range(count)]
    finally:
        with PDFIUM_LOCK:
            pdf.close()


def _draw(pdf: pdfium.PdfDocument, index: int) -> Image.Image:
    with PDFIUM_LOCK:
        image: Image.Image = pdf[index].render(scale=RENDER_DPI / 72).to_pil()
    return image


def _photo(data: bytes) -> Image.Image:
    try:
        with Image.open(BytesIO(data)) as image:
            return _fit(ImageOps.exif_transpose(image))  # phone photos carry their rotation in EXIF
    except (OSError, Image.DecompressionBombError) as exc:
        raise DocumentError(f"unreadable image: {exc}", FileProblem.DAMAGED) from exc


def _fit(image: Image.Image) -> Image.Image:
    """Upright, straight and at most MAX_SIDE_PX on its long side."""
    image = image.convert("RGB")
    scale = MAX_SIDE_PX / max(image.size)
    if scale < 1:
        size = (round(image.width * scale), round(image.height * scale))
        image = image.resize(size, Image.Resampling.LANCZOS)
    return deskew(image)


def _page(index: int, image: Image.Image) -> RenderedPage:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    png = buffer.getvalue()
    return RenderedPage(index, png, image.width, image.height, hashlib.sha256(png).hexdigest())


def to_jpeg(png: bytes, quality: int = 90) -> bytes:
    """A smaller copy of a page for model calls; models are billed by pixels, not bytes."""
    with Image.open(BytesIO(png)) as image:
        buffer = BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue()
