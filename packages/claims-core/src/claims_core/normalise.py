"""Turn printed text into typed values.

Readers copy text as printed; only this module interprets it.

Every function is total: it returns None (or the cleaned text) instead of raising, because a
value that cannot be parsed is a finding for review, not a crash.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")
_ISO_DATE = re.compile(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})")
_DMY_DATE = re.compile(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})")
_TEXT_DATE = re.compile(r"(\d{1,2})\s+([A-Za-z]{3})[A-Za-z]*\.?,?\s+(\d{4})")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_EDGE_NOISE = " \t:;|,.-_~'\"`"
# A trailing parenthesised code, as in "Dengue fever (A90)"; OCR often reads "(" as "{" or "[".
_TRAILING_CODE = re.compile(r"\s*[({\[]+\s*([^()\[\]{}]{1,12}?)\s*[)}\]]*\s*$")
_TITLES = frozenset({"mr", "mrs", "ms", "miss", "master", "dr", "shri", "smt"})
_SEX = re.compile(r"(?<![A-Za-z])(male|female|m|f)(?![A-Za-z])", re.IGNORECASE)
# On the claims pack the right person's name, misread, scores 0.67 or more and another person's
# 0.40 or less. Of 1,225 pairs of different members, 5 score above this line.
SAME_PERSON = 0.55


def clean_text(text: str) -> str:
    """Collapse whitespace and strip punctuation OCR leaves at the edges (': Nisha Karve|')."""
    return " ".join(text.split()).strip(_EDGE_NOISE)


def parse_amount(text: str) -> Decimal | None:
    """The first amount in the text: 'Rs 1,08,000.00' -> 108000.00. Indian grouping is fine."""
    match = _AMOUNT.search(text.replace(" ", ""))
    if match is None:
        return None
    try:
        return Decimal(match.group().replace(",", ""))
    except InvalidOperation:
        return None


def parse_int(text: str) -> int | None:
    match = re.search(r"\d+", text)
    return int(match.group()) if match else None


def parse_date(text: str) -> date | None:
    """ISO (2026-11-21), day first (21/11/2026) or with a month name (21 Nov 2026)."""
    for pattern, order in ((_ISO_DATE, "ymd"), (_DMY_DATE, "dmy")):
        match = pattern.search(text)
        if match:
            parts = dict(zip(order, (int(g) for g in match.groups()), strict=True))
            return _safe_date(parts["y"], parts["m"], parts["d"])
    match = _TEXT_DATE.search(text)
    if match and match.group(2).lower() in _MONTHS:
        month = _MONTHS.index(match.group(2).lower()) + 1
        return _safe_date(int(match.group(3)), month, int(match.group(1)))
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def clean_name(text: str) -> str:
    """A person's name as printed, minus OCR edge noise.

    Names are written in title case, so a word that starts with a lower-case "l" followed by
    another letter is an OCR misreading of a capital "I" ("lnamdar" -> "Inamdar").
    """
    words = [re.sub(r"^l(?=[a-z])", "I", word) for word in clean_text(text).split()]
    return " ".join(words)


def name_key(text: str) -> str:
    """Comparison key for names: letters only, case-folded ('Dr. A. Mehta' ~ 'dr a mehta')."""
    return " ".join("".join(ch for ch in word if ch.isalpha()) for word in text.casefold().split())


def similarity(a: str, b: str) -> float:
    """0 to 1; 1 means identical after case folding."""
    return SequenceMatcher(None, a.casefold(), b.casefold()).ratio()


def name_match(a: str, b: str) -> float:
    """0 to 1: how well two names could be the same person's.

    Every word of the shorter name is matched with its best word in the longer one, and the worst
    of those matches is the score. So one different surname is enough to tell two people apart,
    while a title, a missing middle name, another word order or an initial is not.
    """
    shorter, longer = sorted((name_words(a), name_words(b)), key=len)
    return min((max(_word_match(w, other) for other in longer) for w in shorter), default=1.0)


def same_person(a: str, b: str) -> bool:
    return name_match(a, b) >= SAME_PERSON


def name_words(text: str) -> list[str]:
    """The words of a name in lower case, without titles."""
    return [word for word in name_key(text).split() if word not in _TITLES]


def _word_match(a: str, b: str) -> float:
    if 1 in (len(a), len(b)):  # an initial matches any word it starts
        return float(a[0] == b[0])
    return similarity(a, b)


def hospital_key(text: str) -> str:
    """Comparison key for hospitals: letters and digits only. It allows for no misreading, because
    money depends on it: a name that was misread is one that nobody knows yet."""
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def split_diagnosis(text: str) -> tuple[str, str | None]:
    """'Dengue fever (A90)' -> ('Dengue fever', 'A90'). The code is the ICD-10 code as printed."""
    cleaned = clean_text(text)
    match = _TRAILING_CODE.search(cleaned)
    if match is None or match.start() == 0:
        return cleaned, None
    return cleaned[: match.start()].strip(_EDGE_NOISE), match.group(1).strip()


def parse_sex(text: str) -> str | None:
    """'50/M' or 'Female' -> 'M' or 'F'."""
    match = _SEX.search(text.replace("/", " "))
    return match.group(1)[0].upper() if match else None


def code_key(text: str) -> str:
    """Policy and bill numbers: upper case, no spaces; OCR's '$' for 'S' and 'O' for '0' fixed."""
    compact = re.sub(r"\s+", "", text).upper().replace("$", "S")
    return re.sub(r"(?<=\d)O|O(?=\d)", "0", compact)
