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
from PIL import Image, ImageOps

from claims_infra.documents.deskew import deskew
from claims_infra.errors import DocumentError

RENDER_DPI = 200  # A4 at 200 DPI is 1654 x 2339 px: sharp enough for OCR, cheap for models
MAX_SIDE_PX = 2400  # phone photos are scaled down to this, so they cost the same as a scan
MAX_PAGES_PER_FILE = 60
Image.MAX_IMAGE_PIXELS = 60_000_000  # refuse decompression bombs

# PDFium is not thread-safe: two threads inside it at once crash the process (seen as SIGSEGV).
# Rendering is fast, so PDF work is serialised and the slow step (OCR) still runs in parallel.
PDFIUM_LOCK = threading.Lock()  # PDFium is not thread-safe: one document at a time

MEDIA_TYPES = {b"%PDF": "application/pdf", b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png"}


@dataclass(frozen=True)
class RenderedPage:
    index: int  # page number within its file, from 0
    png: bytes
    width: int
    height: int
    sha256: str
    dhash: str  # 64-bit difference hash in hex: near-identical pages have nearby hashes


def sniff_media_type(data: bytes) -> str | None:
    """The file type from its first bytes; the file name and declared type are not trusted."""
    return next((kind for magic, kind in MEDIA_TYPES.items() if data.startswith(magic)), None)


def render_file(data: bytes) -> list[RenderedPage]:
    media_type = sniff_media_type(data)
    if media_type == "application/pdf":
        images = _pdf_pages(data)
    elif media_type is not None:
        images = [_photo(data)]
    else:
        raise DocumentError("unsupported file type: only PDF, JPEG and PNG are accepted")
    return [_page(index, image) for index, image in enumerate(images)]


def _pdf_pages(data: bytes) -> list[Image.Image]:
    with PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            raise DocumentError(f"unreadable PDF: {exc}") from exc
        try:
            if len(pdf) > MAX_PAGES_PER_FILE:
                raise DocumentError(f"PDF has {len(pdf)} pages; the limit is {MAX_PAGES_PER_FILE}")
            pages = [pdf[i].render(scale=RENDER_DPI / 72).to_pil() for i in range(len(pdf))]
        finally:
            pdf.close()
    return [_fit(page) for page in pages]


def _photo(data: bytes) -> Image.Image:
    try:
        with Image.open(BytesIO(data)) as image:
            return _fit(ImageOps.exif_transpose(image))  # phone photos carry their rotation in EXIF
    except (OSError, Image.DecompressionBombError) as exc:
        raise DocumentError(f"unreadable image: {exc}") from exc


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
    return RenderedPage(
        index, png, image.width, image.height, hashlib.sha256(png).hexdigest(), dhash(image)
    )


def dhash(image: Image.Image) -> str:
    """Difference hash: is each pixel of a 9x8 greyscale thumbnail brighter than its neighbour?"""
    small = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = small.tobytes()  # one byte per pixel in greyscale
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | int(pixels[row * 9 + col] > pixels[row * 9 + col + 1])
    return f"{bits:016x}"


def to_jpeg(png: bytes, quality: int = 90) -> bytes:
    """A smaller copy of a page for model calls; models are billed by pixels, not bytes."""
    with Image.open(BytesIO(png)) as image:
        buffer = BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=quality)
        return buffer.getvalue()
