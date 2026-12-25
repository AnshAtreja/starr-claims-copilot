"""A page in Hindi, read by two models, as the English values the rules work on."""

from collections.abc import Iterator

import pytest

from claims_core.contract import DocType
from claims_core.day_care import FIELD as DAY_CARE
from claims_core.fraud import name_age_mismatch
from claims_core.hindi.page import in_english, spelled_as_printed
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.merge import AGREED, DOUBTFUL, GROUNDED
from claims_core.ocr import Box
from claims_core.policy import RuleBook
from claims_core.readings import (
    FieldReading,
    LineItem,
    Method,
    PageReading,
    WrittenLine,
    reading_from_text,
)

SUMMARY = DocType.DISCHARGE_SUMMARY
PAGE = {
    "hospital": "जीवन ज्योति नेत्रालय", "patient_name": "रमेश कुमार", "sex": "पुरुष", "age": "५८ वर्ष",
    "admission_date": "12 नवंबर 26", "diagnosis": "दाहिनी आँख का मोतियाबिंद",
}  # fmt: skip
ENGLISH = {
    "hospital": "Jeevan Jyoti Netralaya", "patient_name": "Ramesh Kumar",
    "diagnosis": "Cataract of the right eye",
}  # fmt: skip


def first(**changed: str | None) -> PageReading:
    return reading_from_text("summary#1", SUMMARY, {**PAGE, **changed})


def second(*lines: WrittenLine, **changed: str) -> HindiPage:
    copied = {**PAGE, **changed}
    return HindiPage({n: Written(t, ENGLISH.get(n)) for n, t in copied.items()}, lines=lines)


def test_a_page_is_in_hindi_when_a_model_copied_hindi_from_it(book: RuleBook) -> None:
    assert first().in_hindi
    bill = PageReading(
        "bill#1", DocType.BILL, {}, (LineItem("दवाइयाँ", "500", None, Method.LLM, 0.7),)
    )
    assert bill.in_hindi
    for page in (first(), bill):  # and it stays one once its values are in English
        assert in_english(page, None, book.hindi, book.terms).in_hindi
    english = reading_from_text("s#1", SUMMARY, {"patient_name": "Kiran Bhosale", "age": "५८"})
    assert not english.in_hindi


def test_what_two_models_read_the_same_is_sure(book: RuleBook) -> None:
    page = in_english(first(), second(), book.hindi, book.terms)
    assert {name: field.value for name, field in page.fields.items()} == {
        "hospital": "Jeevan Jyoti Netralaya", "patient_name": "Ramesh Kumar", "sex": "M",
        "age": "58", "admission_date": "2026-11-12", "diagnosis": "Cataract of the right eye",
    }  # fmt: skip
    assert page.fields["diagnosis"].raw == PAGE["diagnosis"]  # the officer sees what it rests on
    hindi = [field for name, field in page.fields.items() if name != "age"]  # digits, read by one
    assert {(f.method, f.confidence) for f in hindi} == {(Method.MODELS, GROUNDED)}


def test_two_readings_of_a_date_are_shown_to_an_officer(book: RuleBook) -> None:
    page = in_english(first(), second(admission_date="17 नवंबर 26"), book.hindi, book.terms)
    date = page.fields["admission_date"]
    assert (date.value, date.alternative, date.confidence) == ("2026-11-17", "2026-11-12", DOUBTFUL)


def test_a_reading_that_is_no_date_gives_way_to_one_that_is(book: RuleBook) -> None:
    page = in_english(first(), second(admission_date="1२ नवबर"), book.hindi, book.terms)
    date = page.fields["admission_date"]
    assert (date.value, date.confidence) == ("2026-11-12", DOUBTFUL)


def test_a_models_wrong_english_does_not_count(book: RuleBook) -> None:
    wrong = HindiPage({"diagnosis": Written("मोतियाबिंद", "Fever")})
    once = first(diagnosis="मोतियाबिंद")
    found = in_english(once, wrong, book.hindi, book.terms).fields["diagnosis"]
    assert (found.value, found.alternative, found.confidence) == ("Cataract", "Fever", DOUBTFUL)


@pytest.mark.parametrize(
    ("field", "other"),
    [("patient_name", "सुरेश कुमार"), ("diagnosis", "बायीं आँख का मोतियाबिंद")],
)
def test_nearly_the_same_letters_are_not_the_same_name_or_eye(
    book: RuleBook, field: str, other: str
) -> None:
    page = in_english(first(), second(**{field: other}), book.hindi, book.terms)
    assert page.fields[field].confidence == DOUBTFUL


def test_two_readings_of_a_word_that_the_list_lacks_are_not_the_same(book: RuleBook) -> None:
    """Both say "operation", which is not enough: the list cannot tell of what."""
    once, again = first(diagnosis="टॉन्सिल का ऑपरेशन"), second(diagnosis="गिल्टी का ऑपरेशन")
    found = in_english(once, again, book.hindi, book.terms).fields["diagnosis"]
    assert (found.method, found.confidence) == (Method.LLM, DOUBTFUL)


def test_a_wrong_spelling_of_a_name_does_not_count(book: RuleBook) -> None:
    """The model names another person; the letters on the page say who it is."""
    wrong = HindiPage({"patient_name": Written("रमेश कुमार", "Suresh Kumar")})
    name = in_english(first(), wrong, book.hindi, book.terms).fields["patient_name"]
    assert (name.value, name.alternative, name.confidence) == (
        "Ramesh Kumar", "Suresh Kumar", DOUBTFUL,
    )  # fmt: skip


def test_values_in_latin_letters_stay_as_on_any_page(book: RuleBook) -> None:
    both = FieldReading("ip_no", "IP 211", "IP211", Method.AGREED, AGREED, Box(1, 2, 3, 4))
    one = FieldReading("doctor", "Dr. S. P. Verma", "Dr. S. P. Verma", Method.LLM, DOUBTFUL)
    noise = FieldReading("procedure", "ae e 1", "ae e 1", Method.OCR, 0.4)
    fields = {**first().fields, "ip_no": both, "doctor": one, "procedure": noise}
    again = second(ip_no="IP 217", doctor="Dr. S. P. Verma")
    page = in_english(PageReading("s#1", SUMMARY, fields), again, book.hindi, book.terms)
    assert page.fields["ip_no"] == both  # OCR and a model agree, and OCR can read this
    assert page.fields["doctor"].confidence == GROUNDED  # OCR did not, but a second model does
    assert "procedure" not in page.fields  # what OCR alone sees in Hindi is noise


def test_a_number_that_the_second_model_did_not_see_is_one_to_look_at(book: RuleBook) -> None:
    number = FieldReading("ip_no", "IP 211", "IP211", Method.LLM, GROUNDED)
    once = PageReading("s#1", SUMMARY, {**first().fields, "ip_no": number})
    found = in_english(once, second(), book.hindi, book.terms).fields["ip_no"]
    assert (found.value, found.confidence) == ("IP211", DOUBTFUL)
    assert in_english(once, None, book.hindi, book.terms).fields["ip_no"] == number  # nobody looked


def test_one_number_in_dispute_puts_all_numbers_of_the_page_in_doubt(book: RuleBook) -> None:
    """Two readers who differ on one digit may share a mistake on another, and nothing shows it."""
    by_ocr_too = FieldReading("ip_no", "IP 211", "IP211", Method.AGREED, AGREED)
    once = PageReading("s#1", SUMMARY, {**first().fields, "ip_no": by_ocr_too})
    fields = in_english(once, second(age="५३ वर्ष"), book.hindi, book.terms).fields
    assert (fields["age"].value, fields["age"].alternative) == ("53", "58")
    admitted = fields["admission_date"]
    assert (admitted.method, admitted.confidence) == (Method.MODELS, DOUBTFUL)  # read alike
    assert {fields[name].confidence for name in ENGLISH} == {GROUNDED}  # our list checks words
    assert fields["ip_no"] == by_ocr_too  # OCR does not make a model's mistakes


def test_a_line_of_a_bill_is_in_doubt_if_the_readers_differ_on_the_age(book: RuleBook) -> None:
    # On a bad photo of HI-4 both read 9,000 as 4,000. They also read two different ages.
    lines, charge = (("दवाइयाँ", "4,000"),), Charge(Written("दवाइयाँ", "Medicines"), "4,000")
    once = reading_from_text("bill#1", DocType.BILL, {"age": "47"}, lines)
    for age, confidence in (("47", GROUNDED), ("64", DOUBTFUL)):
        again = HindiPage({"age": Written(age)}, (charge,))
        (line,) = in_english(once, again, book.hindi, book.terms).line_items
        assert (line.amount, line.method, line.confidence) == (4000, Method.MODELS, confidence)


def test_without_a_second_model_code_reads_what_it_can(book: RuleBook) -> None:
    page = in_english(first(), None, book.hindi, book.terms)
    assert page.fields["patient_name"].value == "Ramesh Kumar"
    assert page.fields["diagnosis"].value == "Right eye cataract"
    assert page.fields["admission_date"].value == "2026-11-12"
    assert {page.fields[name].confidence for name in ENGLISH} == {DOUBTFUL}


def test_a_misread_of_one_model_is_never_shown_as_sure(book: RuleBook) -> None:
    """Each digit changed to each other digit, each letter to one that looks like it, and each value
    left out, in one of the two copies: what comes out is right, or marked."""
    right = in_english(first(), second(), book.hindi, book.terms).fields
    for name, misread in _misreads():
        without = {n: Written(t, ENGLISH.get(n)) for n, t in PAGE.items() if n != name}
        for page in (
            in_english(first(**{name: misread}), second(), book.hindi, book.terms),
            in_english(
                first(),
                second(**{name: misread}) if misread else HindiPage(without),
                book.hindi,
                book.terms,
            ),
        ):
            assert page.fields.keys() == right.keys(), (name, misread)
            found = page.fields[name]
            assert found.value == right[name].value or found.confidence == DOUBTFUL, misread


def _misreads() -> Iterator[tuple[str, str | None]]:
    for name, text in PAGE.items():
        yield name, None
        for at, sign in enumerate(text):
            for alike in ("0123456789", "०१२३४५६७८९", "पयष", "मभ", "बव", "रस", "तन", "दढ", "जच"):
                if sign in alike:
                    others = alike.replace(sign, "")
                    yield from ((name, text[:at] + other + text[at + 1 :]) for other in others)


def test_a_date_with_a_short_year_is_not_lost_if_one_model_left_it_out(book: RuleBook) -> None:
    page = in_english(first(admission_date="14/8/26"), HindiPage(), book.hindi, book.terms)
    date = page.fields["admission_date"]
    assert (date.value, date.confidence) == ("2026-08-14", DOUBTFUL)


def test_a_hospital_that_a_model_spelled_letter_by_letter_is_put_right(book: RuleBook) -> None:
    text = "संजीवनी अस्पताल, रायपुर"
    spelled = HindiPage({"hospital": Written(text, "Sanjeevani Aspatal, Raipur")})
    found = in_english(first(hospital=text), spelled, book.hindi, book.terms).fields["hospital"]
    assert (found.value, found.confidence) == ("Sanjeevani Hospital, Raipur", GROUNDED)


def test_what_only_the_second_model_found_is_one_to_look_at(book: RuleBook) -> None:
    page = in_english(first(diagnosis=None), second(), book.hindi, book.terms)
    found = page.fields["diagnosis"]
    assert (found.value, found.confidence) == ("Cataract of the right eye", DOUBTFUL)


def test_a_value_is_found_on_the_page_by_its_line(book: RuleBook) -> None:
    here = Box(10, 20, 300, 50)
    line = WrittenLine("निदान: दाहिनी आंख का मोतियाबिंद", "Diagnosis: right eye cataract", here)
    page = in_english(first(), second(line), book.hindi, book.terms)
    assert page.fields["diagnosis"].box == here
    assert page.fields["patient_name"].box is None
    assert page.lines == (line,)


def test_the_bill_lines_and_the_total_are_read_together(book: RuleBook) -> None:
    lines = (("दवाइयाँ", "4,500"), ("दस्ताने", "500"))
    once = reading_from_text("bill#1", DocType.BILL, {"printed_total": "5,000"}, lines)
    charges = tuple(Charge(Written(text), amount) for text, amount in lines)
    again = HindiPage({"printed_total": Written("8,000")}, charges)
    page = in_english(once, again, book.hindi, book.terms)
    assert page.value("printed_total") == "5000"  # as the lines add up
    assert page.line_sum() == 5_000


@pytest.mark.parametrize("text", ["डे केयर", "डे-केयर प्रक्रिया"])
def test_day_care_counts_wherever_it_stands_on_the_summary(book: RuleBook, text: str) -> None:
    line = WrittenLine(text, "Day care", Box(1, 2, 3, 4))
    page = in_english(first(), second(line), book.hindi, book.terms)
    assert page.fields[DAY_CARE].value == "day care"
    assert page.fields[DAY_CARE].box == line.box
    assert DAY_CARE not in in_english(first(), second(), book.hindi, book.terms).fields


def test_a_name_takes_the_spelling_of_the_id_card(book: RuleBook) -> None:
    page = in_english(first(patient_name="लक्ष्मी देवी"), None, book.hindi, book.terms)
    assert page.value("patient_name") == "Lakshmi Devi"
    assert spelled_as_printed(page, ["Laxmi Devi"]).value("patient_name") == "Laxmi Devi"
    assert spelled_as_printed(page, []) == page


def test_of_two_readings_of_a_name_the_one_on_the_id_card_is_taken(book: RuleBook) -> None:
    again = HindiPage({"patient_name": Written("रमेश कुंभार", "Ramesh Kumbhar")})
    page = in_english(first(), again, book.hindi, book.terms)
    name = spelled_as_printed(page, ["Ramesh Kumar"]).fields["patient_name"]
    assert (name.value, name.alternative, name.confidence) == (
        "Ramesh Kumar", "Ramesh Kumbhar", DOUBTFUL,
    )  # fmt: skip


def test_another_person_stays_another_person(book: RuleBook, read, make_case) -> None:
    card = read(DocType.ID_CARD, {"member_name": "Suresh Yadav"})
    page = in_english(first(), second(), book.hindi, book.terms)
    page = spelled_as_printed(page, ["Suresh Yadav"])
    assert page.value("patient_name") == "Ramesh Kumar"
    assert list(name_age_mismatch.detect(make_case(card, page)))


def test_a_name_that_two_models_read_alike_is_not_a_misread_one(
    book: RuleBook, read, make_case
) -> None:
    """Anita resembles Sunita as a misread name would, so one reading alone is not enough."""
    card, once = (
        read(DocType.ID_CARD, {"member_name": "Sunita Yadav"}),
        first(patient_name="अनीता यादव"),
    )
    again = HindiPage({"patient_name": Written("अनीता यादव", "Anita Yadav")})
    twice = in_english(once, again, book.hindi, book.terms)
    assert list(name_age_mismatch.detect(make_case(card, twice)))
    alone = in_english(once, None, book.hindi, book.terms)
    assert not list(name_age_mismatch.detect(make_case(card, alone)))


def test_a_name_in_latin_letters_is_never_respelled(book: RuleBook) -> None:
    page = in_english(first(patient_name="Lakshmi Devi"), None, book.hindi, book.terms)
    assert spelled_as_printed(page, ["Laxmi Devi"]).value("patient_name") == "Lakshmi Devi"
