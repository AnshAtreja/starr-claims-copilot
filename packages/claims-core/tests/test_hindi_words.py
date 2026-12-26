"""The word list: what a text in Hindi is in English, and when a model's English counts."""

import re

import pytest

from claims_core.hindi.words import OR, Meaning, WordList
from claims_core.policy import RuleBook

LINES = {
    "कमरा किराया (जनरल वार्ड)": "room_rent", "बेड चार्ज": "room_rent", "नर्सिंग शुल्क": "nursing",
    "डॉक्टर विजिट": "doctor_visits", "परामर्श शुल्क": "doctor_visits", "सर्जन की फीस": "surgeon",
    "बेहोशी के डॉक्टर": "anaesthetist", "ऑपरेशन थिएटर शुल्क": "ot", "ओ.टी. चार्ज": "ot",
    "दवाइयाँ": "pharmacy", "इम्प्लांट": "implants", "जाँच शुल्क": "diagnostics",
    "दस्ताने": "gloves", "एडमिशन किट": "admission kit", "टेलीफोन शुल्क": "telephone charges",
    "परिचारक का भोजन": "diet charges for attendant", "दस्तावेज़ शुल्क": "documentation charges",
    "साथ वाले का खाना": "diet charges for attendant", "नर्स चार्ज": "nursing",
}  # fmt: skip


@pytest.mark.parametrize(("hindi", "kind"), LINES.items())
def test_a_bill_line_means_to_the_policy_what_its_english_does(
    book: RuleBook, hindi: str, kind: str
) -> None:
    line = book.terms.bill_line(book.hindi.translate(hindi, None, book.terms).english or "")
    assert line is not None
    assert (line.item or line.category.value) == kind


def test_the_list_has_a_word_for_everything_the_policy_names(book: RuleBook) -> None:
    """Except countries: a place is spelled like a name, not translated."""
    terms = book.terms
    named = {entry.item or entry.category.value for entry in terms.bill_lines}
    named |= {*terms.conditions, *terms.exclusion_hints, "accident", "icu", "both eyes"}
    known = {seen for words in book.hindi.words for seen in terms.sees(words.split(OR)[0])}
    assert named - known == {"treatment outside India"}


def test_a_right_translation_is_sure(book: RuleBook) -> None:
    said = book.hindi.translate("सर्जन की फीस", "Surgeon's fee", book.terms)
    assert said == Meaning("Surgeon's fee", sure=True)


@pytest.mark.parametrize(
    ("hindi", "model"),
    [("मोतियाबिंद की सर्जरी", "Phaco surgery"), ("पट्टी और सुई", "Bandage and needle")],
)
def test_a_synonym_is_right_too(book: RuleBook, hindi: str, model: str) -> None:
    assert book.hindi.translate(hindi, model, book.terms) == Meaning(model, sure=True)


@pytest.mark.parametrize(
    ("hindi", "model", "ours"),
    [
        ("दस्ताने", "Medicines", "Gloves"),  # never paid, so it must not become a line that is
        ("मोतियाबिंद", "Dengue fever", "Cataract"),  # would lose the limit of the sub-limit
        ("दोनों आँखों में मोतियाबिंद", "Cataract", "Both eyes cataract"),  # one limit, not two
    ],
)
def test_where_the_list_knows_better_it_counts_and_the_officer_sees_both(
    book: RuleBook, hindi: str, model: str, ours: str
) -> None:
    assert book.hindi.translate(hindi, model, book.terms) == Meaning(ours, False, model)


@pytest.mark.parametrize(
    ("hindi", "model"),
    [("कम सुनाई देना", "Hard of hearing"), ("नाक की हड्डी टेढ़ी", "Deviated septum")],
)
def test_a_known_word_among_unknown_ones_does_not_overrule_the_model(
    book: RuleBook, hindi: str, model: str
) -> None:
    """The list has "low" and "nose", which say too little about the whole."""
    assert book.hindi.known(hindi)
    assert book.hindi.translate(hindi, model, book.terms) == Meaning(model, sure=False)


@pytest.mark.parametrize(
    ("hindi", "model"),
    [
        ("खून की कमी", "Anaemia"),  # and not "blood" with "low"
        ("शरीर में पानी की कमी", "Dehydration of the body"),
        ("शुगर की जाँच", "Sugar investigations"),  # not everybody who is tested has diabetes
        ("बेहोशी", "Unconsciousness"),
        ("बेहोशी का चार्ज", "Anaesthesia"),
    ],
)
def test_words_that_mean_something_else_together_or_in_two_ways(
    book: RuleBook, hindi: str, model: str
) -> None:
    assert book.hindi.translate(hindi, model, book.terms).english == model


def test_a_text_that_denies_something_is_always_one_to_look_at(book: RuleBook) -> None:
    for model in ("No cataract", "Cataract"):
        assert not book.hindi.translate("मोतियाबिंद नहीं है", model, book.terms).sure


def test_what_the_model_adds_to_the_policy_makes_it_unsure(book: RuleBook) -> None:
    said = book.hindi.translate("हर्निया", "Inguinal hernia", book.terms)  # that one has a limit
    assert said == Meaning("Inguinal hernia", sure=False)


def test_a_code_that_is_not_on_the_page_is_left_out(book: RuleBook) -> None:
    """Models know the ICD-10 code of an illness. On a discharge summary it can set a limit."""
    assert book.hindi.translate("टाइफाइड", "Typhoid fever (A01.0)", book.terms) == Meaning(
        "Typhoid fever", sure=True
    )
    kept = book.hindi.translate("टाइफाइड (A01.0)", "Typhoid fever (A01.0)", book.terms)
    assert kept == Meaning("Typhoid fever (A01.0)", sure=True)


def test_an_unknown_word_keeps_the_models_english_and_is_marked(book: RuleBook) -> None:
    assert book.hindi.translate("मास्क", "Mask", book.terms) == Meaning("Mask", sure=False)
    assert book.hindi.translate("मास्क", None, book.terms) == Meaning("मास्क", sure=False)
    said = book.hindi.translate("टॉन्सिल का ऑपरेशन", "Tonsil operation", book.terms)
    assert said == Meaning("Tonsil operation", sure=False)  # "operation" alone is not enough


@pytest.mark.parametrize(
    ("hindi", "model", "english"),
    [("खून की जाँच", "Blood tests", "Blood investigations"), ("दवाइयाँ", "Drugs", "Medicines")],
)
def test_a_synonym_that_the_policy_does_not_know_is_put_in_its_words(
    book: RuleBook, hindi: str, model: str, english: str
) -> None:
    assert book.terms.bill_line(model) is None
    assert book.hindi.translate(hindi, model, book.terms) == Meaning(english, sure=True)
    assert book.terms.bill_line(english) is not None


def test_plastic_surgery_need_not_be_cosmetic(book: RuleBook) -> None:
    """After a burn it is paid. So the list must not turn it into what the policy excludes."""
    said = book.hindi.translate("प्लास्टिक सर्जरी", "Plastic surgery", book.terms)
    assert said == Meaning("Plastic surgery", sure=True)
    assert not book.terms.sees("Plastic surgery")


def test_a_changed_number_is_unsure(book: RuleBook) -> None:
    assert book.hindi.translate("कमरा किराया 3 दिन", "Room rent 3 days", book.terms).sure
    assert not book.hindi.translate("कमरा किराया 3 दिन", "Room rent 8 days", book.terms).sure


def test_a_word_inside_another_word_does_not_count(book: RuleBook) -> None:
    """The list has the word for "fever", which must not be found in the middle of another."""
    assert book.hindi.known("महाबुखारी") == ()


@pytest.mark.parametrize("other", ["दवाखाना", "औषधालय", "सिरिंज", "नेत्रालय"])
def test_another_word_with_the_same_beginning_does_not_count(book: RuleBook, other: str) -> None:
    """A dispensary is no medicine, a syringe no head and an eye hospital no eye."""
    assert book.hindi.known(other) == ()


def test_platelets_are_no_plate(book: RuleBook) -> None:
    assert book.hindi.known("प्लेट लगाई") == (("plate",),)
    assert book.hindi.known("प्लेटलेट कम")[0] == ("platelets", "platelet")


def test_a_broken_pattern_is_found_when_the_list_is_loaded() -> None:
    with pytest.raises(re.error):
        WordList(version="t", words={"gloves": ("(दस्तान",)})
