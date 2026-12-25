"""What code can read in Hindi by itself: which texts are in it, its digits, dates and sexes.

People write the same word in several ways ("नवम्बर", "नवंबर"), and so do models that copy it. `fold`
makes them one, so that every comparison allows for it.
"""

import re
import unicodedata

from claims_core.fields import Kind
from claims_core.normalise import similarity

HINDI = "\u0900-\u0963\u0971-\u097f"  # letters and signs, without the digits
ALIKE = 0.8  # share of the letters that two copies of one text have in common, or more

_WORD = re.compile(f"[{HINDI}]+")
_RUPEES = frozenset({"रु", "रू", "रुपये", "रुपए", "रुपया", "रूपये"})  # on English bills too
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_NASAL = re.compile("[ङञणनम]\u094d(?=[क-ह])")  # a nasal joined to the next letter: "म्ब" for "ंब"
_FOLDS = str.maketrans(
    {"ँ": "ं", "ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "\u093c": "", "\u200c": "", "\u200d": ""}
)


def is_hindi(text: str) -> bool:
    """Whether the text has a word in Hindi letters. Digits and "रु." for rupees do not count."""
    return any(word not in _RUPEES for word in _WORD.findall(text))


def fold(text: str) -> str:
    """One spelling for the ways a word is written: nasals, dots below, long and short vowels."""
    text = unicodedata.normalize("NFC", text).translate(_FOLDS)
    return " ".join(_NASAL.sub("ं", text).casefold().split())


def alike(a: str, b: str) -> bool:
    """Whether two texts can be copies of one. "Ramesh" and "Suresh" are alike too."""
    return similarity(fold(a), fold(b)) >= ALIKE


def numbers(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\d+", text.translate(_DIGITS)))


def plain(kind: Kind, text: str) -> str:
    """Dates, numbers and sexes in Hindi, written the way the parsers in normalise.py know."""
    text = text.translate(_DIGITS)
    if kind is Kind.DATE:
        return _plain_date(text)
    if kind is Kind.SEX:
        return _plain_sex(text)
    return text


_MONTHS = {
    "Jan": ("जनवरी", "जन"), "Feb": ("फरवरी", "फर"), "Mar": ("मार्च",), "Apr": ("अप्रैल", "अप्रेल"),
    "May": ("मई",), "Jun": ("जून",), "Jul": ("जुलाई",), "Aug": ("अगस्त",),
    "Sep": ("सितंबर", "सित"), "Oct": ("अक्टूबर", "अक्तूबर"), "Nov": ("नवंबर", "नव"),
    "Dec": ("दिसंबर", "दिस"),
}  # fmt: skip
_MONTH_OF = {fold(name): month for month, names in _MONTHS.items() for name in names}
_WITH_MONTH = re.compile(rf"(\d{{1,2}})[\s.,/-]*([{HINDI}]+)[\s.,/-]*(\d{{4}}|\d{{2}})(?!\d)")
# By hand a year is often two digits. Only those of a stay: "12/05/68" may be a birth in 1968.
_SHORT_YEAR = re.compile(r"(?<!\d)(\d{1,2})\s*([-/.])\s*(\d{1,2})\s*\2\s*([23]\d)(?!\d)")


def _plain_date(text: str) -> str:
    text = _SHORT_YEAR.sub(r"\1/\3/20\4", text)
    return _WITH_MONTH.sub(_named_month, fold(text))


def _named_month(match: re.Match[str]) -> str:
    day, word, year = match.groups()
    month = _MONTH_OF.get(word)
    if month is None or (len(year) == 2 and year[0] not in "23"):
        return match.group()
    return f"{day} {month} {year if len(year) == 4 else '20' + year}"


_SEXES = {
    "M": frozenset(map(fold, ("पुरुष", "पु", "मेल", "नर"))),
    "F": frozenset(map(fold, ("महिला", "स्त्री", "म", "फीमेल", "औरत"))),
}


def _plain_sex(text: str) -> str:
    words = set(_WORD.findall(fold(text)))
    said = [sex for sex, names in _SEXES.items() if words & names]
    return said[0] if len(said) == 1 else text  # "पुरुष/महिला" is the printed form, not an answer
