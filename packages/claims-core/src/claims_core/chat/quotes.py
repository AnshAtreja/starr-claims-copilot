"""Is a quote really in its source? Nothing the chat says is shown before this has looked.

In a clause or in the working the words must stand one after the other, and what is shown is the
source's own text, not the copy of it. A page is a picture to the model, and OCR is the second
reader: it misreads letters, so a few may differ, but every word must be there and every digit the
same. Where OCR saw another digit, or cannot read the page, the officer is asked to compare. Where
OCR reads the page well and the words are not on it, the quote fails.

A quote can be word for word and still say the opposite: "history of diabetes" out of "No history of
diabetes". So a quote that leaves out a "no" or "not" of its sentence fails too.
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from itertools import pairwise

from claims_core.chat.sources import Page, Passage, Source
from claims_core.citations import fold
from claims_core.ocr import Box, OcrPage, union_all

SHORTEST = 3  # letters and digits; anything shorter is on every page
ALIKE = 0.8  # share of the quote's letters that OCR must have seen in the same order
WORD_ALIKE = 0.65  # the same for each word, or one wrong word could hide in a long quote
# OCR's mean confidence on a page, from which it can say that something is not there. On the claims
# pack 209 of the 226 typed pages reach it, and 51 of the 60 handwritten ones do not.
READABLE = 0.85

_NEGATIONS = frozenset(
    {"no", "not", "nil", "none", "nor", "never", "neither", "without", "cannot", "negative",
     "denies", "denied"}
)  # fmt: skip
_TOKEN = re.compile(r"\S+")
_EDGES = ".,;:!?()[]{}<>|*'\"-\u2013\u2014_~"


class Standing(StrEnum):
    PROVEN = "proven"
    COMPARE = "compare"  # only the model read it: the officer compares it with the page


@dataclass(frozen=True)
class Quote:
    source: Source
    words: str
    standing: Standing = Standing.PROVEN
    box: Box | None = None  # where OCR saw the words on the page


@dataclass(frozen=True)
class _Word:
    text: str  # lower case, without the punctuation around it
    sentence: int
    box: Box | None = None

    @property
    def letters(self) -> str:
        return _letters(self.text)


def find(source: Source, words: str) -> Quote | None:
    """The quote with how far it is proven, or None: then nothing may rest on it."""
    if len(_letters(words)) < SHORTEST:
        return None
    if isinstance(source, Page):
        return _on_page(source, words)
    return _in_passage(source, words)


def _in_passage(passage: Passage, quote: str) -> Quote | None:
    said = _split(quote)
    text: list[_Word] = []
    places: list[tuple[int, int]] = []  # of each word in the passage
    sentence = 0
    for token in _TOKEN.finditer(passage.text):
        for word in _split(token.group()):
            text.append(_Word(word, sentence))
            places.append(token.span())
        sentence += token.group().endswith((".", ";"))
    for start in range(len(text) - len(said) + 1):
        there = text[start : start + len(said)]
        if [word.text for word in there] == said and _keeps_every_no(said, there, text):
            first, last = places[start], places[start + len(said) - 1]
            return Quote(passage, passage.text[first[0] : last[1]].rstrip(",;:"))
    return None


def _on_page(page: Page, quote: str) -> Quote | None:
    text = _words_of(page.ocr)
    there = _closest(quote, text)
    if there is None:
        readable = page.ocr.mean_confidence >= READABLE
        return None if readable else Quote(page, quote, Standing.COMPARE)
    if not _keeps_every_no(_split(quote), there, text):
        return None
    same_digits = _digits(word.text for word in there) == _digits([quote])
    standing = Standing.PROVEN if same_digits else Standing.COMPARE
    return Quote(page, quote, standing, union_all(word.box for word in there if word.box))


def _words_of(page: OcrPage) -> list[_Word]:
    """In reading order. A row that starts in lower case carries on the sentence of the one above;
    otherwise a row is a sentence, because forms and bills have no full stops."""
    words: list[_Word] = []
    sentence = 0
    for row in page.rows:
        if not row.text[:1].islower():
            sentence += 1
        for word in row.words:
            words.extend(_Word(text, sentence, word.box) for text in _split(word.text))
    return words


def _closest(quote: str, text: Sequence[_Word]) -> Sequence[_Word] | None:
    """The run of words most like the quote, by letters alone: OCR splits and joins words. A run
    with the same digits comes before one that is closer by its letters."""
    said = [_letters(word) for word in _split(quote)]
    matcher = SequenceMatcher(None, "", "".join(said), autojunk=False)
    longest = len("".join(said)) / ALIKE * (2 - ALIKE)  # no longer run can be alike enough
    best: tuple[tuple[bool, float], Sequence[_Word]] | None = None
    for start in range(len(text)):
        letters = ""
        for end in range(start, len(text)):
            letters += text[end].letters
            if len(letters) > longest:
                break
            matcher.set_seq1(letters)
            if min(matcher.real_quick_ratio(), matcher.quick_ratio()) < ALIKE:
                continue
            run = text[start : end + 1]
            score = (_digits([letters]) == _digits([quote]), matcher.ratio())
            better = score[1] >= ALIKE and (best is None or score > best[0])
            if better and _alike(matcher, run, said):
                best = (score, run)
    return best[1] if best else None


def _alike(matcher: SequenceMatcher[str], run: Sequence[_Word], said: Sequence[str]) -> bool:
    """Every word on either side has most of its letters on the other."""
    blocks = matcher.get_matching_blocks()
    on_page = [(b.a, b.a + b.size) for b in blocks]
    in_quote = [(b.b, b.b + b.size) for b in blocks]
    return _covered([word.letters for word in run], on_page) and _covered(said, in_quote)


def _covered(words: Iterable[str], matched: Sequence[tuple[int, int]]) -> bool:
    start = 0
    for word in words:
        end = start + len(word)
        same = sum(max(0, min(end, stop) - max(start, begin)) for begin, stop in matched)
        if len(word) >= SHORTEST and same < WORD_ALIKE * len(word):
            return False
        start = end
    return True


def _keeps_every_no(said: Sequence[str], there: Sequence[_Word], text: Sequence[_Word]) -> bool:
    """The quote has the negations of the sentences it is from and no other. "No" before a number
    is short for "number" ("Bill No 31199"): a quote may leave that one out."""
    touched = {word.sentence for word in there}
    words = [word.text for word in text if word.sentence in touched]
    negations = Counter(filter(_negates, words))
    numbered = Counter(
        word
        for word, after in pairwise(words)
        if word == "no" and any(ch.isdigit() for ch in after)
    )
    return negations - numbered <= Counter(filter(_negates, said)) <= negations


def _negates(word: str) -> bool:
    return word in _NEGATIONS or word.endswith("n't")


def _split(text: str) -> list[str]:
    return [word for word in (part.strip(_EDGES) for part in fold(text).split()) if word]


def _letters(text: str) -> str:
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _digits(texts: Iterable[str]) -> str:
    return "".join(ch for text in texts for ch in text if ch.isdigit())
