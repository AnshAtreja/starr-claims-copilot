"""One text of a page in Hindi as an English value, checked by code (ADR-0017).

Digits, dates and a sex are read by code alone. The name of a person or a hospital is spelled, not
translated, and a model's spelling is checked by its consonants. Any other word is looked up in our
own list.
"""

from dataclasses import dataclass

from claims_core.fields import FieldSpec, Kind, canonical, same_value
from claims_core.hindi.names import in_usual_words, romanise, same_name, share_of_name
from claims_core.hindi.reading import Written
from claims_core.hindi.script import alike, is_hindi, numbers, plain
from claims_core.hindi.words import Meaning, WordList
from claims_core.normalise import clean_name, clean_text
from claims_core.terms import TermTable

IN_WORDS = frozenset({Kind.TEXT, Kind.NAME, Kind.DIAGNOSIS})  # the other kinds are digits or a sign
_TRANSLATED = frozenset({"diagnosis", "procedure", "room_type"})  # the other texts are names


@dataclass(frozen=True)
class Translator:
    words: WordList
    terms: TermTable

    def text(self, written: Written) -> Meaning:
        if not is_hindi(written.text):
            return Meaning(clean_text(written.text), sure=True)
        return self.words.translate(written.text, written.english, self.terms)

    def field(self, spec: FieldSpec, written: Written) -> Meaning:
        if spec.kind in IN_WORDS and is_hindi(written.text):
            if spec.name in _TRANSLATED:
                return self.text(written)
            return _spelled(written, person=spec.kind is Kind.NAME)
        value = canonical(spec.kind, plain(spec.kind, written.text))
        return Meaning(value, sure=value is not None)

    def one_line(self, a: str, b: str) -> bool:
        """Whether two copies can be of one line of a bill."""
        known = self.words.known(a)
        return alike(a, b) or (known != () and known == self.words.known(b))

    def same_text(self, a: str, b: str) -> bool:
        """Whether two models read the same. Nearly all letters are not enough: "right eye" and
        "left eye" differ by a few of them. So the words of our list and the numbers must be the
        same, and where one copy has a word that the list lacks, nearly all letters as well."""
        words, one, other = self.words, numbers(a), numbers(b)
        if words.known(a) != words.known(b) or not (one <= other or other <= one):
            return False
        return alike(a, b) or (words.knows_all(a) and words.knows_all(b))

    def same_field(self, spec: FieldSpec, a: str, b: str) -> bool:
        if spec.kind in IN_WORDS and spec.name in _TRANSLATED:
            return self.same_text(a, b)
        if spec.kind in IN_WORDS:
            return same_name(a, b)
        one, other = (canonical(spec.kind, plain(spec.kind, text)) for text in (a, b))
        return one is not None and other is not None and same_value(spec.kind, one, other)


def _spelled(written: Written, *, person: bool) -> Meaning:
    """A model's spelling of a person's name counts if it sounds like the Hindi. For a hospital or a
    doctor with degrees, half the words are enough to use it, but not to be sure of it."""
    ours, theirs = romanise(clean_text(written.text)), clean_name(written.english or "")
    if not theirs:
        return Meaning(ours, sure=True)
    if not person:
        theirs = in_usual_words(theirs, written.text)
    share = share_of_name(written.text, theirs)
    if same_name(written.text, theirs) if person else share >= 0.5:
        return Meaning(theirs, sure=person or share == 1)
    return Meaning(ours, sure=False, instead=theirs)
