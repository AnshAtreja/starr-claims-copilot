"""Names from Hindi letters into Latin ones, and which two spellings can be one name."""

from itertools import combinations

import pytest

from claims_core.hindi.names import can_be_one, in_usual_words, romanise, same_name

USUAL = {
    "रमेश कुमार": "Ramesh Kumar", "सुरेश यादव": "Suresh Yadav", "लक्ष्मी देवी": "Laxmi Devi",
    "प्रिया शर्मा": "Priya Sharma", "अनिल वर्मा": "Anil Verma", "सुनीता गुप्ता": "Sunita Gupta",
    "विजय सिंह": "Vijay Singh", "आशा पाटिल": "Asha Patil", "मोहम्मद इरफान": "Mohammed Irfan",
    "कमलेश मिश्रा": "Kamlesh Mishra", "राजेन्द्र प्रसाद": "Rajendra Prasad",
    "सुधीर भंडारी": "Sudhir Bhandari", "फातिमा शेख": "Fatima Sheikh", "ज्ञानेश्वर": "Gyaneshwar",
    "शिवम त्रिपाठी": "Shivam Tripathi", "संजय जोशी": "Sanjay Joshi", "अजय": "Ajay",
    "विनोद खन्ना": "Vinod Khanna",
}  # fmt: skip


@pytest.mark.parametrize(("hindi", "latin"), USUAL.items())
def test_a_name_is_the_one_people_spell_in_english(hindi: str, latin: str) -> None:
    assert same_name(romanise(hindi), latin)


def test_no_two_different_names_are_one() -> None:
    names = [*USUAL.values(), *(romanise(hindi) for hindi in USUAL)]
    assert not [
        (a, b) for a, b in combinations(names, 2)
        if same_name(a, b) and names.index(a) % len(USUAL) != names.index(b) % len(USUAL)
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("a", "b"), [("Ramesh Kumar", "Suresh Kumar"), ("Anita Rao", "Sunita Rao"), ("", "Ramesh")]
)
def test_a_different_consonant_is_a_different_name(a: str, b: str) -> None:
    assert not same_name(a, b)
    assert not can_be_one(a, b)


@pytest.mark.parametrize(
    ("hindi", "spellings"),
    [
        ("मोहम्मद इरफान", ("Mohd Irfan", "Md. Irfan", "Muhammad Irfan")),
        ("ओमप्रकाश शर्मा", ("Om Prakash Sharma", "O P Sharma")),
        ("राम लाल", ("Ramlal", "Ram Lal Meena")),
        ("राठौड़", ("Rathod", "Rathore")),
        ("सुरेंद्र चौधरी", ("Surender Choudhary", "Surendra Chaudhari", "S. Chowdhury")),
        ("ज्ञानेश्वर गायकवाड़", ("Dnyaneshwar Gaikwad", "Gyaneshwar Gaikwar")),
        ("दुबे", ("Dubey", "Dube")),
        ("विश्वास", ("Biswas", "Vishwas")),
        ("नूरजहाँ", ("Noorjahan", "Noor Jahan")),
        ("बलदेव", ("Baldev", "Baldeo")),
        ("आर. के. श्रीवास्तव", ("R K Srivastava", "R. K. Shrivastav")),
        ("सैयद हुसैन", ("Syed Hussain", "Sayyed Husain")),
    ],
)
def test_the_usual_spellings_of_a_name_are_the_same(hindi: str, spellings: tuple[str, ...]) -> None:
    assert [latin for latin in spellings if not same_name(hindi, latin)] == []


@pytest.mark.parametrize(
    ("hindi", "latin"),
    [
        ("आशा", "Usha"),
        ("सुनील", "Sonal"),
        ("मनीष", "Manisha"),
        ("विजय", "Vijaya"),
        ("जया", "Jiya"),
        ("करण", "Kiran"),
        ("पटेल", "Patil"),
    ],
)
def test_other_vowels_can_be_another_name(hindi: str, latin: str) -> None:
    """Neither the same nor surely two people, so an officer compares the name with the page."""
    assert can_be_one(hindi, latin)
    assert not same_name(hindi, latin)


def test_a_title_a_middle_name_and_an_initial_make_no_difference() -> None:
    assert same_name("Smt. Lakshmi Devi", "Laxmi Devi")
    assert same_name("Ramesh Kumar Yadav", "Ramesh Yadav")
    assert same_name(romanise("डॉ. एस. पी. वर्मा"), "Dr. S. P. Varma")
    assert same_name(romanise("डॉ. एस. पी. वर्मा"), "Suresh Verma")


@pytest.mark.parametrize(
    ("name", "text", "usual"),
    [
        ("Sanjeevani Aspatal, Raipur", "संजीवनी अस्पताल, रायपुर", "Sanjeevani Hospital, Raipur"),
        ("Shri Ram Aspataal", "श्रीराम अस्पताल", "Shri Ram Hospital"),
        ("City Klinik", "सिटी क्लिनिक", "City Clinic"),
        ("Asha Kidney Center", "आशा किडनी सेंटर", "Asha Kidney Centre"),
        ("Alok Netralaya, Ujjain", "आलोक नेत्रालय, उज्जैन", "Alok Netralaya, Ujjain"),
    ],
)
def test_a_hospital_is_called_what_an_english_bill_calls_it(
    name: str, text: str, usual: str
) -> None:
    assert in_usual_words(name, text) == usual


def test_hospitals_and_what_is_already_in_latin_letters() -> None:
    assert romanise("सरस्वती अस्पताल, Pune 411001") == "Sarasvati Hospital, Pune 411001"
    assert can_be_one("जीवन ज्योति नेत्रालय", "Jeevan Jyoti Netralaya")
