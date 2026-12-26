"""Our own list of hospital words in Hindi, `rulesets/hindi-*.yaml`: how code checks a translation.

A bill line in Hindi is paid by what its words mean, so a model's English must not decide alone.
Where the list knows a word and the model says something else, the list counts. Where a text has a
word that the list lacks, the model's English is used and marked, and an officer compares it with
the page.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from claims_core.hindi.script import HINDI, fold, numbers
from claims_core.normalise import clean_text
from claims_core.terms import TermTable

OR = " or "  # between the English words for one thing; the first is the one we use
_LATIN = re.compile(r"[a-z][a-z0-9.\-]*")  # English inside a Hindi text: "ICU", "H25.1"
_HINDI_WORD = re.compile(f"[{HINDI}]+")
_BRACKET = re.compile(r"\s*[(\[][^()\[\]]*[)\]]")

type Word = tuple[str, ...]  # one thing in English: "operation", "surgery"
type _Found = tuple[tuple[int, int], Word]  # from where to where in the text


@dataclass(frozen=True)
class Meaning:
    """A text in English, and whether code can tell by itself that this is what it says."""

    english: str | None
    sure: bool
    instead: str | None = None  # what a model made of it, where the list knows better


class WordList(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str
    words: Mapping[str, tuple[str, ...]]  # English -> how it begins in Hindi (regular expressions)
    small: frozenset[str] = frozenset()  # Hindi words that change nothing, such as "of" and "fee"

    @model_validator(mode="after")
    def _compiles(self) -> Self:
        assert self._patterns  # raises re.error, which stops the load of the file
        return self

    @cached_property
    def _patterns(self) -> tuple[tuple[Word, re.Pattern[str]], ...]:
        at_the_start = f"(?<![{HINDI}])"
        return tuple(
            (
                tuple(english.split(OR)),
                re.compile(f"{at_the_start}(?:{'|'.join(map(fold, hindi))})"),
            )
            for english, hindi in self.words.items()
        )

    @cached_property
    def _small(self) -> frozenset[str]:
        return frozenset(map(fold, self.small))

    def known(self, text: str) -> tuple[Word, ...]:
        """The words of a text that the list has, in the text's order. English words in it are known
        as well."""
        return tuple(dict.fromkeys(word for _, word in self._find(fold(text))))

    def knows_all(self, text: str) -> bool:
        """Whether no word of the text is new to the list."""
        folded = fold(text)
        places = [place for place, _ in self._find(folded)]
        return all(
            word.group() in self._small
            or any(start < word.end() and word.start() < end for start, end in places)
            for word in _HINDI_WORD.finditer(folded)
        )

    def _find(self, folded: str) -> list[_Found]:
        """Of two entries at one place the longer counts."""
        found = [(m.span(), word) for word, hindi in self._patterns for m in hindi.finditer(folded)]
        found += [(m.span(), (m.group().rstrip(".-"),)) for m in _LATIN.finditer(folded)]
        kept: list[_Found] = []
        for (start, end), word in sorted(found, key=lambda one: one[0][0] - one[0][1]):
            if all(end <= first or last <= start for (first, last), _ in kept):
                kept.append(((start, end), word))
        return sorted(kept)

    def translate(self, text: str, model: str | None, terms: TermTable) -> Meaning:
        """The English of a text, given what a model says it is (None: no model was asked).

        The wording table decides whether two texts mean the same to the policy."""
        known, model = self.known(text), _without_additions(model or "", text) or None
        if not known:
            return Meaning(model or clean_text(text), sure=False)
        ours = " ".join(word[0] for word in known).capitalize()
        if model is None:
            return Meaning(ours, sure=self.knows_all(text))
        said = [_said(word, model, terms) for word in known]
        same = terms.sees(" ".join(s or word[0] for s, word in zip(said, known, strict=True)))
        there = terms.sees(model)
        knows_all = self.knows_all(text)
        # The list overrules a model on what the policy names, and on what it can read in full. One
        # word that it knows is not enough: "lack of water" is dehydration, and not "lack".
        if same - there or (knows_all and not any(said)):
            return Meaning(ours, sure=False, instead=model)
        same_numbers = numbers(model) == numbers(text)
        nothing_new = knows_all and not there - same
        for name, word in zip(said, known, strict=True):
            if name and terms.sees(word[0]) - terms.sees(name):  # to the policy a "test" is nothing
                model = _named(name).sub(word[0], model)  # but it knows "investigations"
        model = model[0].upper() + model[1:]
        return Meaning(model, sure=all(said) and same_numbers and nothing_new)


def _without_additions(english: str, text: str) -> str:
    """Models like to add what they know, such as the ICD-10 code of an illness. A bracket with a
    number that is not on the page is not a translation, and a code could set a limit."""
    there = numbers(text)
    kept = _BRACKET.sub(lambda b: b.group() if numbers(b.group()) <= there else "", english)
    return clean_text(kept)


def _named(name: str) -> re.Pattern[str]:
    return re.compile(rf"\b{re.escape(name)}(s|es)?\b", re.IGNORECASE)


def _said(word: Word, english: str, terms: TermTable) -> str | None:
    """The name a model used for a thing, or our own if the policy sees the same in both."""
    for name in word:
        if _named(name).search(english):
            return name
    meaning = terms.sees(word[0])
    return word[0] if meaning and meaning <= terms.sees(english) else None
