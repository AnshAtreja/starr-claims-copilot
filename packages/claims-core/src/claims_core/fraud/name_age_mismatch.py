"""name_age_mismatch: the documents are not all about the same person.

Names are compared with the ID card's. A misread name still resembles it and another surname does
not, so one reader is enough. Ages are digits, which a misread can turn into any other age, so an
age counts only when both readers saw it.
"""

from collections.abc import Iterator
from datetime import date

from claims_core.contract import DocType
from claims_core.contract import FraudFlag as Flag
from claims_core.fraud.case import Case
from claims_core.member import age_on
from claims_core.normalise import name_match, parse_date
from claims_core.readings import FieldReading
from claims_core.resolve import DOC_NAMES
from claims_core.signals import Evidence, Signal

CODE, VERSION = Flag.NAME_AGE_MISMATCH, "1"
# On the claims pack the right person's name, misread, scores 0.67 or more and another person's
# 0.40 or less. Of 1,225 pairs of different members, 5 score above this line.
SAME_PERSON = 0.55
AGE_TOLERANCE = 1  # hospitals often print the age as this year minus the birth year
NAMED = (DocType.BILL, DocType.DISCHARGE_SUMMARY, DocType.LAB_REPORT, DocType.PRESCRIPTION)
AGED = (DocType.BILL, DocType.DISCHARGE_SUMMARY)


def detect(case: Case) -> Iterator[Signal]:
    names = _other_names(case)
    if names:
        yield Signal(CODE, VERSION, "Patient name differs between documents", names)
    ages = _conflicting_ages(case)
    if ages:
        yield Signal(CODE, VERSION, "Patient age differs between documents", ages)


def _other_names(case: Case) -> tuple[Evidence, ...]:
    """The ID card's name and every name that cannot be the same person's; empty if all agree."""
    card = next((p for p in case.of_type(DocType.ID_CARD) if p.value("member_name")), None)
    resolved = case.facts.value("patient_name")
    if card is not None:
        known, member = card.fields["member_name"].seen, card.value("member_name")
        reference = Evidence("name on the ID card", member or "", card.page_id, "member_name")
    elif resolved is not None:  # no card: the name most documents agree on
        known, reference = (resolved,), Evidence("name on most documents", resolved)
    else:
        return ()
    others = tuple(
        Evidence(f"name on the {DOC_NAMES[page.doc_type]}", page.value("patient_name") or "",
                 page.page_id, "patient_name")
        for page in case.of_type(*NAMED)
        if page.value("patient_name") and not _same_person(known, page.fields["patient_name"])
    )  # fmt: skip
    return (reference, *others) if others else ()


def _same_person(known: tuple[str, ...], name: FieldReading) -> bool:
    return any(name_match(a, b) >= SAME_PERSON for a in known for b in name.seen)


def _conflicting_ages(case: Case) -> tuple[Evidence, ...]:
    """Every stated age, if no choice between what the readers saw makes them fit; else empty."""
    stated: list[tuple[set[int], Evidence]] = []
    for page in case.of_type(*AGED):
        age = page.fields.get("age")
        if age is not None and age.value is not None and age.read_twice:
            label = f"age on the {DOC_NAMES[page.doc_type]}"
            seen = {int(value) for value in age.seen}
            stated.append((seen, Evidence(label, age.value, page.page_id, "age")))
    stated += _ages_from_birth(case)
    lowest = {age for ages, _ in stated for age in ages}
    fits = any(
        all(any(low <= age <= low + AGE_TOLERANCE for age in ages) for ages, _ in stated)
        for low in lowest
    )
    return () if fits or len(stated) < 2 else tuple(evidence for _, evidence in stated)


def _ages_from_birth(case: Case) -> list[tuple[set[int], Evidence]]:
    admission = parse_date(case.facts.value("admission_date") or "")
    found: list[tuple[set[int], Evidence]] = []
    for card in case.of_type(DocType.ID_CARD):
        born = card.fields.get("dob")
        if admission is None or born is None or born.value is None or not born.read_twice:
            continue
        ages = {age_on(date.fromisoformat(seen), admission) for seen in born.seen}
        at_admission = str(age_on(date.fromisoformat(born.value), admission))
        label = "age from the ID card's date of birth"
        found.append((ages, Evidence(label, at_admission, card.page_id, "dob")))
    return found
