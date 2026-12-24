"""Draws the papers of a made-up claim: a bill, a discharge summary and an ID card, laid out like
those of the claims pack. They are clean prints, so they try the rules and the way to them, and say
nothing about how well a bad photo is read."""

from collections.abc import Mapping, Sequence
from datetime import date
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field

from claims_core.member import age_on
from claims_worker.context import ClaimFile

type Row = str | tuple[str, str]  # one text, or a text and an amount at the right

WIDTH, MARGIN, AMOUNTS_END, LINE = 1240, 90, 1100, 58  # pixels, about 150 to the inch


class Room(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: str
    rate: int
    days: int


class Papers(BaseModel):
    """What the papers say."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    patient: str
    born: date
    sum_insured: int
    hospital: str
    admitted: date
    discharged: date
    summary_says: str | None = None  # one more line on the discharge summary
    diagnosis: str
    procedure: str
    room: Room | None = None
    bill: tuple[tuple[str, int], ...]
    misprints: dict[str, str] = Field(default={})  # on the bill: what should stand there, what does

    @property
    def policy_number(self) -> str:
        return f"TEST-{self.id}"


def draw_claim(papers: Papers, plan_name: str) -> list[ClaimFile]:
    pages = {
        "bill.png": bill(papers),
        "summary.png": summary(papers),
        "card.png": card(papers, plan_name),
    }
    return [ClaimFile(name, draw(rows)) for name, rows in pages.items()]


def bill(p: Papers) -> list[Row]:
    room = p.room
    lines: list[Row] = [(name, f"{amount:,}.00") for name, amount in p.bill]
    rows = [
        p.hospital,
        "FINAL BILL / INVOICE",
        f"Bill No: {p.id}",
        f"Bill Date: {p.discharged}",
        *_patient(p, "Patient"),
        f"Policy No: {p.policy_number}",
        f"Admitted: {p.admitted}",
        f"Discharged: {p.discharged}",
        *([f"Room: {room.type} @ Rs {room.rate:,}/day x {room.days}"] if room else []),
        ("Particulars", "Amount (Rs)"),
        *lines,
        ("TOTAL", f"{sum(amount for _, amount in p.bill):,}.00"),
    ]
    return [_misprinted(row, p.misprints) for row in rows]


def summary(p: Papers) -> list[Row]:
    return [
        p.hospital,
        "DISCHARGE SUMMARY",
        *_patient(p, "Name"),
        f"IP No: IP-{p.id}",
        f"Date of admission: {p.admitted}",
        f"Date of discharge: {p.discharged}",
        *([p.summary_says] if p.summary_says else []),
        f"Diagnosis: {p.diagnosis}",
        f"Procedure: {p.procedure}",
        "Course in hospital: uneventful. Discharged in a stable condition.",
    ]


def card(p: Papers, plan_name: str) -> list[Row]:
    return [
        "Starr Health",
        "MEMBER ID CARD",
        f"Member: {p.patient}",
        f"Policy no: {p.policy_number}",
        f"Plan: {plan_name}",
        f"DOB: {p.born}",
        f"Sum insured: Rs {p.sum_insured:,}",
    ]


def _misprinted(row: Row, misprints: Mapping[str, str]) -> Row:
    if isinstance(row, tuple):
        return misprints.get(row[0], row[0]), misprints.get(row[1], row[1])
    return misprints.get(row, row)


def _patient(p: Papers, label: str) -> list[str]:
    return [f"{label}: {p.patient}", f"Age: {age_on(p.born, p.admitted)}"]


def draw(rows: Sequence[Row]) -> bytes:
    """Pillow's own font, so that the page is the same on every machine."""
    font = ImageFont.load_default(size=30)
    page = Image.new("L", (WIDTH, 2 * MARGIN + LINE * len(rows)), 255)
    pen = ImageDraw.Draw(page)
    for n, row in enumerate(rows):
        text, amount = row if isinstance(row, tuple) else (row, "")
        top = MARGIN + LINE * n
        pen.text((MARGIN, top), text, fill=0, font=font)
        pen.text((AMOUNTS_END, top), amount, fill=0, font=font, anchor="ra")
    out = BytesIO()
    page.save(out, "PNG")
    return out.getvalue()
