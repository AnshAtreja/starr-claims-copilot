"""Page rendering, deskew and OCR on images generated here: no claim documents involved."""

import shutil
import weakref
from io import BytesIO

import pytest
from PIL import Image, ImageDraw, ImageFont

from claims_infra.documents import render
from claims_infra.documents.deskew import skew_angle
from claims_infra.documents.render import render_file, sniff_media_type
from claims_infra.errors import DocumentError, FileProblem, about_file


def text_lines_image(angle: float = 0.0) -> Image.Image:
    """A white page with dark bars where lines of text would be, tilted by `angle` degrees."""
    image = Image.new("RGB", (1200, 900), "white")
    draw = ImageDraw.Draw(image)
    for row in range(10):
        y = 120 + row * 60
        for x in range(150, 1050, 110):
            draw.rectangle((x, y, x + 90, y + 22), fill="black")
    return image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white")


def encode(image: Image.Image, kind: str) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=kind)
    return buffer.getvalue()


def test_file_type_comes_from_the_bytes_not_the_name() -> None:
    assert sniff_media_type(encode(text_lines_image(), "JPEG")) == "image/jpeg"
    assert sniff_media_type(encode(text_lines_image(), "PDF")) == "application/pdf"
    assert sniff_media_type(b"MZ\x90\x00 not a document") is None


def locked_pdf() -> bytes:
    """An empty PDF that asks for a password: the one PDFium tries by itself does not fit."""
    parts = [b"1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj",
             b"2 0 obj <</Type /Pages /Kids [] /Count 0>> endobj",
             b"3 0 obj <</Filter /Standard /V 1 /R 2 /P -4 /O <%s> /U <%s>>> endobj"
             % (b"00" * 32, b"11" * 32)]  # fmt: skip
    body, places = b"%PDF-1.4\n", list[int]()
    for part in parts:
        places.append(len(body))
        body += part + b"\n"
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    return body + (
        b"xref\n0 4\n0000000000 65535 f \n%strailer <</Size 4 /Root 1 0 R /Encrypt 3 0 R"
        b" /ID [<00> <00>]>>\nstartxref\n%d\n%%%%EOF" % (table, len(body))
    )


def pdf_of(pages: int) -> bytes:
    page, buffer = Image.new("L", (20, 20)), BytesIO()
    page.save(buffer, format="PDF", save_all=True, append_images=[page] * (pages - 1))
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        (b"<html>not a claim document</html>", FileProblem.WRONG_TYPE),
        (b"%PDF-1.7 and then nothing", FileProblem.DAMAGED),
        (encode(text_lines_image(), "JPEG")[:400], FileProblem.DAMAGED),
        (locked_pdf(), FileProblem.LOCKED),
        (pdf_of(61), FileProblem.TOO_LONG),
    ],
)
def test_a_file_that_cannot_be_read_says_what_is_wrong_with_it(
    data: bytes, problem: FileProblem
) -> None:
    with pytest.raises(DocumentError) as refused, about_file("bill.pdf"):
        render_file(data)
    assert (refused.value.problem, refused.value.file) == (problem, "bill.pdf")


def test_a_pdf_renders_one_png_per_page_deterministically() -> None:
    pdf = encode(text_lines_image(), "PDF")
    first, again = render_file(pdf), render_file(pdf)
    assert len(first) == 1
    assert first[0].png.startswith(b"\x89PNG")
    assert first[0].sha256 == again[0].sha256  # same bytes in, same page key out


def test_a_long_pdf_never_has_two_drawn_pages_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    first, *others = (Image.new("RGB", (width, 200), "white") for width in (180, 216, 252))
    buffer = BytesIO()
    first.save(buffer, format="PDF", resolution=72, save_all=True, append_images=others)
    fit, drawn, at_once = render._fit, list[weakref.ref[Image.Image]](), list[int]()

    def watched(image: Image.Image) -> Image.Image:
        drawn.append(weakref.ref(image))
        at_once.append(sum(page() is not None for page in drawn))
        return fit(image)

    monkeypatch.setattr(render, "_fit", watched)
    pages = render_file(buffer.getvalue())
    assert at_once == [1, 1, 1]
    assert [(page.index, page.width) for page in pages] == [(0, 500), (1, 600), (2, 700)]


@pytest.mark.parametrize("tilt", [-4.0, 1.0, 3.0])
def test_skew_is_measured_to_within_half_a_degree(tilt: float) -> None:
    assert abs(skew_angle(text_lines_image(tilt)) + tilt) <= 0.5


def test_a_straight_page_is_left_alone() -> None:
    assert skew_angle(text_lines_image(0.0)) == 0.0


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract is not installed")
def test_tesseract_returns_words_with_boxes_and_line_numbers() -> None:
    from claims_infra.documents.ocr import TesseractOcr

    image = Image.new("RGB", (1400, 300), "white")
    font = ImageFont.load_default(size=56)
    ImageDraw.Draw(image).text((60, 100), "Patient: Kiran Bhosale", fill="black", font=font)
    page = TesseractOcr().read(encode(image, "PNG"))
    assert "Patient: Kiran Bhosale" in page.text
    assert all(word.box.x1 > word.box.x0 for word in page.words)
    assert len({word.line for word in page.words}) == 1


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract is not installed")
def test_a_page_that_takes_too_long_has_no_words_instead_of_stopping_the_claim() -> None:
    from claims_infra.documents.ocr import TesseractOcr

    page = TesseractOcr(limit_s=0.001).read(encode(text_lines_image(), "PNG"))
    assert (page.width, page.height) == (1200, 900)
    assert page.words == ()
