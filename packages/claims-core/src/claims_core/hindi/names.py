"""Names of people and hospitals, from Hindi into Latin letters, and which two can be one name.

`romanise` spells a name letter by letter. English spells one Hindi name in several ways ("Laxmi",
"Lakshmi"), so names are compared by their sound. The consonants say whether two can be one name at
all: Anita is not Sunita. The vowels say whether they surely are: Asha and Usha need a second look.
"""

import re
import unicodedata
from collections.abc import Callable, Sequence

from claims_core.normalise import name_words

_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j",
    "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th",
    "द": "d", "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y",
    "र": "r", "ल": "l", "ळ": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}  # fmt: skip
_FLAP = "ṛ"  # "ड़", for which English has "d" or "r": Rathod, Rathore
_DOTTED = {
    "क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": _FLAP, "ढ": f"{_FLAP}h", "फ": "f", "य": "y",
}  # fmt: skip
_VOWELS = {
    "अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "ai",
    "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e", "ॲ": "a",
}  # fmt: skip
_SIGNS = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
    "ौ": "au", "ॉ": "o", "ॅ": "e", "\u094d": "",
}  # fmt: skip
_NUKTA, _NASALS = "\u093c", "ंँ"
_UNSAID = "ə"  # the vowel that every bare consonant carries; often not spoken
_PLACES = {
    "अस्पताल": "Hospital", "हस्पताल": "Hospital", "सेंटर": "Centre", "क्लिनिक": "Clinic",
    "नर्सिंग": "Nursing",
}  # fmt: skip
_USUAL = _PLACES | {  # not spelled letter by letter in English
    "सिंह": "Singh", "राव": "Rao", "बेगम": "Begum", "मो": "Mohd",
    "डॉ": "Dr", "डा": "Dr", "श्रीमती": "Smt", "श्रीमति": "Smt", "सुश्री": "Ms", "कु": "Ms",
}  # fmt: skip
_INITIALS = {  # "एस. पी. वर्मा": the English letters by their names
    "ए": "A", "बी": "B", "सी": "C", "डी": "D", "ई": "E", "एफ": "F", "जी": "G", "एच": "H", "आई": "I",
    "जे": "J", "के": "K", "एल": "L", "एम": "M", "एन": "N", "ओ": "O", "पी": "P", "क्यू": "Q",
    "आर": "R", "एस": "S", "टी": "T", "यू": "U", "वी": "V", "डब्ल्यू": "W", "एक्स": "X", "वाई": "Y",
    "जेड": "Z",
}  # fmt: skip
_WORDS = re.compile(r"[\u0900-\u0963\u0971-\u097f]+")
_LATIN = re.compile("[A-Za-z]+")

type _Sound = list[str]  # a consonant, "" if there is none, and the vowel after it


def romanise(text: str) -> str:
    """'रमेश कुमार' -> 'Ramesh Kumar'. What is not in Hindi letters stays as it is."""
    return _in_latin(text).replace(_FLAP, "r")


def in_usual_words(name: str, text: str) -> str:
    """A hospital's name as a model spelled it, with the words that English has for such places. A
    model that was told to spell names writes "Aspatal". An English bill says "Hospital"."""
    usual = {_by_letters(word): _PLACES[word] for word in _WORDS.findall(text) if word in _PLACES}

    def in_english(word: re.Match[str]) -> str:
        same = (usual[s] for s in usual if _same_consonants(s.lower(), word.group().lower()))
        return next(same, word.group())

    return _LATIN.sub(in_english, name)


def _in_latin(text: str) -> str:
    return _WORDS.sub(lambda word: _spell(word.group()), unicodedata.normalize("NFC", text))


def _spell(word: str) -> str:
    return _USUAL.get(word) or _INITIALS.get(word) or _by_letters(word)


def _by_letters(word: str) -> str:
    sounds = _sounds(word.replace("ज्ञ", "ग्य"))
    _drop_unsaid(sounds)
    return "".join(c + v.replace(_UNSAID, "a") for c, v in sounds).capitalize()


def _sounds(word: str) -> list[_Sound]:
    sounds: list[_Sound] = []
    for at, letter in enumerate(word):
        if letter in _CONSONANTS:
            sounds.append([_CONSONANTS[letter], _UNSAID])
        elif letter in _VOWELS:
            sounds.append(["", _VOWELS[letter]])
        elif letter in _SIGNS and sounds:
            sounds[-1][1] = _SIGNS[letter]
        elif letter == _NUKTA and sounds:
            sounds[-1][0] = _DOTTED.get(word[at - 1], sounds[-1][0])
        elif letter in _NASALS:
            sounds.append(["m" if word[at + 1 : at + 2] in tuple("पफबभम") else "n", ""])
    return sounds


def _drop_unsaid(sounds: list[_Sound]) -> None:
    """Hindi does not speak every inner vowel it could: "कमलेश" is Kamlesh and "राम" is Ram."""
    last = len(sounds) - 1
    if last > 0 and sounds[last][1] == _UNSAID:
        after_consonant = sounds[last - 1][1] == ""
        if not (after_consonant and sounds[last][0] in ("y", "r", "v", "l", "n", "m")):
            sounds[last][1] = ""  # but "मिश्र" is Mishra
    for at in range(last - 1, 0, -1):
        before, here, after = sounds[at - 1 : at + 2]
        if here[1] == _UNSAID and before[1] and after[0] not in ("", "h") and after[1]:
            here[1] = ""


def same_name(a: str, b: str) -> bool:
    """Whether two names, each in Hindi or in Latin letters, sound the same. A title, a missing
    middle name or an initial makes no difference."""
    return _share(a, b, _same_word) == 1


def can_be_one(a: str, b: str) -> bool:
    """Whether two names have the same consonants. If not, they are two people's."""
    return share_of_name(a, b) == 1


def share_of_name(a: str, b: str) -> float:
    """How much of the shorter name is in the longer one, by the consonants, from 0 to 1."""
    return _share(a, b, _same_consonants)


def _share(a: str, b: str, fits: Callable[[str, str], bool]) -> float:
    shorter, longer = sorted((name_words(_in_latin(a)), name_words(_in_latin(b))), key=len)
    there = [word for at in range(len(longer)) for word in _alone_and_joined(longer, at)]
    found = sum(
        any(fits(word, other) for word in _alone_and_joined(shorter, at) for other in there)
        for at in range(len(shorter))
    )
    return found / len(shorter) if shorter else 0.0


def _alone_and_joined(words: Sequence[str], at: int) -> list[str]:
    """A word by itself, and in one with its neighbour: "Om Prakash" is "Omprakash"."""
    return ["".join(words[start:end]) for start, end in ((at, at + 1), (at, at + 2))] + (
        [words[at - 1] + words[at]] if at else []
    )


def _same_consonants(a: str, b: str) -> bool:
    if 1 in (len(a), len(b)):  # an initial matches any word it starts
        return a[0] == b[0]
    (one, _), (other, _) = _spoken(a), _spoken(b)
    return len(one) == len(other) and all(
        x == y or (_FLAP in (x, y) and {x, y} <= {_FLAP, "r", "d"})
        for x, y in zip(one, other, strict=True)
    )


def _same_word(a: str, b: str) -> bool:
    if not _same_consonants(a, b) or 1 in (len(a), len(b)):
        return _same_consonants(a, b)
    (_, one), (_, other) = _spoken(a), _spoken(b)
    fit = all(x == y or {x, y} in _ONE_VOWEL for x, y in zip(one, other, strict=True))
    return fit and (one[-1] == "a") == (other[-1] == "a")  # Manisha is not Manish


_AS_ONE = {  # short forms, and spellings that no sound explains
    "mohd": "mohammad", "md": "mohammad", "kr": "kumar", "sinh": "singh", "begam": "begum",
    "srivastav": "srivastava", "shrivastav": "srivastava", "gupt": "gupta", "yadava": "yadav",
    "syed": "saiyad", "dutta": "datta", "siddiqui": "siddiki", "siddique": "siddiki",
    "iyer": "ayyar", "menon": "menan",
}  # fmt: skip
_AS_SPOKEN = (  # what English spells in several ways
    ("(?<=[ao])w(?![aeiou])", "u"), ("(?<=dh)u(?=r[iy]$)", "a"),  # "Chowdhury", "Chaudhari"
    ("(?<=[ae])o$", "v"),  # "Baldeo", "Baldev"
    ("(?<=nd)[aei]r$", "ra"), ("dny|jn", "gy"),  # "Surender", "Dnyaneshwar"
    ("chh?", "C"), ("ph", "f"), ("sh", "s"), ("x", "ks"), ("[wb]", "v"), ("q", "k"), ("z", "j"),
    ("c(?=[eiy])", "s"), ("c", "k"),
    ("(?<=[^aeiou])h", ""), ("h(?![aeiou])", ""),  # "bh", "Mehta": hardly heard, often left out
    ("(?<=[aeiou])ha$", ""),  # "Kushwaha", "Kushwah"
    ("^y(?=[aeiou])", "Y"),  # a consonant only there
    (r"([^aeiouy])\1+", r"\1"),
)  # fmt: skip
_VOWEL_SOUNDS = (("ee|i|y", "i"), ("oo|u", "u"), ("a[ouw]|o", "o"), ("a[iy]|e", "e"), ("a", "a"))
# "Varma", "Verma"; "Thakur", "Thakor"; "Kamlesh", "Kamalesh"
_ONE_VOWEL = ({"a", "e"}, {"o", "u"}, {"", "a"}, {"", "e"})


def _spoken(word: str) -> tuple[str, list[str]]:
    """The consonants of a word as they sound, and the vowels before, between and after them."""
    word = _AS_ONE.get(word, word)
    for pattern, sound in _AS_SPOKEN:
        word = re.sub(pattern, sound, word)
    vowels = [
        next((sound for start, sound in _VOWEL_SOUNDS if re.match(start, heard)), "")
        for heard in re.split("[^aeiouy]", word)
    ]
    if word.endswith("a") and vowels[-1] != "a":
        vowels[-1] += "a"  # "Vijaya" is not "Vijay"
    starts = "@" if vowels[0] else ""  # "Anita" is not "Nita"
    return starts + re.sub("[aeiouy]", "", word), vowels
