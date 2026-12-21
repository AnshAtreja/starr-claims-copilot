"""OCR output as the domain sees it: words with boxes and confidences, grouped into visual rows.

Tesseract groups words by its own layout analysis, which splits a two-column ID card photo into
a block of labels and a block of values. Grouping words by vertical overlap puts "Member:" and
"Geeta Menon" back on one row, which is what reading a labelled value needs.

On a tilted photo, a value at the right of a row sits higher or lower than its label at the left.
The page's slope is measured from the lines Tesseract itself formed (it follows tilted text), and
rows are grouped on slope-corrected heights. Boxes stay in the page image's own coordinates.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cached_property
from statistics import median

MAX_SLOPE = 0.18  # about 10 degrees; steeper pages are left to the vision model


@dataclass(frozen=True)
class Box:
    """Pixel rectangle on the rendered page image: left, top, right, bottom."""

    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def height(self) -> int:
        return self.y1 - self.y0

    @property
    def centre_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def centre_y(self) -> float:
        return (self.y0 + self.y1) / 2

    def union(self, other: "Box") -> "Box":
        return Box(
            min(self.x0, other.x0),
            min(self.y0, other.y0),
            max(self.x1, other.x1),
            max(self.y1, other.y1),
        )


def union_all(boxes: Iterable[Box]) -> Box | None:
    """The smallest box around all the given boxes, or None when there are none."""
    result: Box | None = None
    for box in boxes:
        result = box if result is None else result.union(box)
    return result


@dataclass(frozen=True)
class OcrWord:
    text: str
    confidence: float  # 0 to 1, as the OCR engine reported it
    box: Box
    line: int = -1  # the OCR engine's own line number for the word; -1 if unknown


@dataclass(frozen=True)
class OcrRow:
    """Words on one visual row, left to right."""

    words: tuple[OcrWord, ...]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)

    @property
    def box(self) -> Box | None:
        return union_all(word.box for word in self.words)


@dataclass(frozen=True)
class OcrPage:
    width: int
    height: int
    words: tuple[OcrWord, ...]
    engine: str  # engine and version, stored with every value read from this page

    @cached_property
    def rows(self) -> tuple[OcrRow, ...]:
        """Words grouped into rows by vertical overlap, top to bottom."""
        return group_rows(self.words)

    @property
    def text(self) -> str:
        return "\n".join(row.text for row in self.rows)

    @property
    def mean_confidence(self) -> float:
        if not self.words:
            return 0.0
        return sum(word.confidence for word in self.words) / len(self.words)


def page_slope(words: Iterable[OcrWord]) -> float:
    """Median rise per pixel across the engine's own lines that are wide enough to measure."""
    lines: dict[int, list[OcrWord]] = {}
    for word in words:
        if word.line >= 0:
            lines.setdefault(word.line, []).append(word)
    slopes: list[float] = []
    for line in lines.values():
        first = min(line, key=lambda w: w.box.x0)
        last = max(line, key=lambda w: w.box.x1)
        run = last.box.centre_x - first.box.centre_x
        if len(line) >= 2 and run > 4 * max(w.box.height for w in line):
            slopes.append((last.box.centre_y - first.box.centre_y) / run)
    slope = median(slopes) if slopes else 0.0
    return max(-MAX_SLOPE, min(MAX_SLOPE, slope))


def group_rows(words: Iterable[OcrWord]) -> tuple[OcrRow, ...]:
    """A word joins the current row when its slope-corrected centre is within half a line height."""
    words = tuple(words)
    slope = page_slope(words)

    def level(word: OcrWord) -> float:
        return word.box.centre_y - slope * word.box.centre_x

    rows: list[list[OcrWord]] = []
    for word in sorted(words, key=level):
        if rows and _on_row(rows[-1], word, level):
            rows[-1].append(word)
        else:
            rows.append([word])
    return tuple(OcrRow(tuple(sorted(row, key=lambda w: w.box.x0))) for row in rows)


def _on_row(row: list[OcrWord], word: OcrWord, level: Callable[[OcrWord], float]) -> bool:
    centre = sum(level(w) for w in row) / len(row)
    height = max(median(w.box.height for w in row), word.box.height)
    return abs(level(word) - centre) <= 0.5 * height
