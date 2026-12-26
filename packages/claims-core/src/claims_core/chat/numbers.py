"""The numbers in a text, so that code can tell when a statement has one that its quotes lack.

"INR 1,08,000.00", "1.08 lakh" and "108000" are one number. A date is its day, month and year,
however it is written. Numbers in words count as well, or a sum could be told in words. The 10 in
"ICD-10" is part of a name: it is the list that the codes of illnesses come from.
"""

import re
from decimal import Decimal

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_DATE = re.compile(r"\b(\d{1,4})([-/.])(\d{1,2})\2(\d{2,4})\b")
_LARGE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?)\b")
_NAME = re.compile(r"\bicd[- ]?10\b")
_MONTH = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_IN_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
    "thousand": 1000,
}  # fmt: skip


def numbers(text: str) -> frozenset[Decimal]:
    text = _NAME.sub("icd", text.casefold())
    text = _DATE.sub(r"\1 \3 \4", text)
    text = _LARGE.sub(_written_out, text)
    found = {_value(match) for match in _NUMBER.findall(text)}
    found |= {Decimal(_IN_WORDS[word]) for word in re.findall(r"[a-z]+", text) if word in _IN_WORDS}
    return frozenset(found | _months(text))


def _value(digits: str) -> Decimal:
    return Decimal(digits.replace(",", ""))


def _written_out(match: re.Match[str]) -> str:
    unit = 100_000 if match[2].startswith("la") else 10_000_000
    return f"{_value(match[1]) * unit:f} "


def _months(text: str) -> set[Decimal]:
    """Months by name. A short one, May and March are other words too ("clause 4.1 may apply"), so
    those count only next to a number."""
    found: set[Decimal] = set()
    for match in _MONTH.finditer(text):
        name = match[1]
        followed = re.match(r"[\s.,-]*\d", text[match.end() :])
        after_a_day = re.search(r"\d(st|nd|rd|th)?[\s.,-]*$", text[: match.start()])
        only_a_month = len(name) > 3 and name != "march"
        if only_a_month or followed or (after_a_day and name != "may"):
            found.add(Decimal(_MONTHS.index(name[:3]) + 1))
    return found
