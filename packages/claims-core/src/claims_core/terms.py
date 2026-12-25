"""How hospitals word things, mapped to policy terms: the shared table in `rulesets/wording-*.yaml`.

Matching is deterministic (regular expressions on lower-cased text, ICD-10 codes by prefix). What
the table cannot place goes to a model task whose answer must quote the policy, and an answer
that cannot be verified goes to an officer: the table never guesses.
"""

import re
from collections.abc import Mapping
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from claims_core.categories import LineCategory
from claims_core.normalise import code_key


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _check_patterns(patterns: tuple[str, ...]) -> None:
    for pattern in patterns:
        re.compile(pattern)  # raises re.error, which stops the load of the file


class Terms(_Frozen):
    match: tuple[str, ...] = ()
    icd10: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _compiles(self) -> Self:
        _check_patterns(self.match)
        return self

    def found_in(self, texts: tuple[str | None, ...], icd10: str | None = None) -> bool:
        """Whether any text matches a pattern, or the ICD-10 code starts with a listed prefix."""
        if any(re.search(p, t.casefold()) for t in texts if t for p in self.match):
            return True
        code = icd_code(icd10)
        return code is not None and any(code.startswith(prefix) for prefix in self.icd10)


class LinePattern(_Frozen):
    category: LineCategory
    item: str | None = None  # the clause 5.1 item, for non-payable lines
    match: tuple[str, ...]

    @model_validator(mode="after")
    def _compiles(self) -> Self:
        _check_patterns(self.match)
        if (self.category is LineCategory.NON_PAYABLE) != (self.item is not None):
            raise ValueError("non-payable lines name their 5.1 item; other lines name none")
        return self


class TermTable(_Frozen):
    version: str
    bill_lines: tuple[LinePattern, ...]
    icu_rooms: tuple[str, ...]
    conditions: Mapping[str, Terms]
    both_eyes: tuple[str, ...]
    exclusion_hints: Mapping[str, Terms]
    accident_hints: Terms

    @model_validator(mode="after")
    def _compiles(self) -> Self:
        _check_patterns(self.icu_rooms)
        _check_patterns(self.both_eyes)
        return self

    def bill_line(self, description: str) -> LinePattern | None:
        """The first table entry whose pattern the line's description matches."""
        text = " ".join(description.casefold().split())
        return next((e for e in self.bill_lines if any(re.search(p, text) for p in e.match)), None)

    def sees(self, text: str) -> frozenset[str]:
        """Everything the policy has a word for in a text: a kind of bill line, a treatment, a hint.
        Two texts in which the table sees the same mean the same to the rules."""
        line = self.bill_line(text)
        named = {**self.conditions, **self.exclusion_hints, "accident": self.accident_hints}
        found = {name for name, terms in named.items() if terms.found_in((text,))}
        found |= {line.item or line.category.value} if line else set()
        found |= {"icu"} if self.is_icu(text) else set()
        found |= {"both eyes"} if self.eyes(text) == 2 else set()
        return frozenset(found)

    def is_icu(self, *texts: str | None) -> bool:
        return any(re.search(p, t.casefold()) for t in texts if t for p in self.icu_rooms)

    def eyes(self, *texts: str | None) -> int:
        both = any(re.search(p, t.casefold()) for t in texts if t for p in self.both_eyes)
        return 2 if both else 1


def icd_code(text: str | None) -> str | None:
    """An ICD-10 code as printed, cleaned of OCR noise: '$52. 5' -> 'S52.5'."""
    if not text:
        return None
    code = code_key(text)
    return code if re.fullmatch(r"[A-Z]\d{2}(\.\d{1,2})?", code) else None
