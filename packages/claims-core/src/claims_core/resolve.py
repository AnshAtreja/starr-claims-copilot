"""One value per claim field, chosen across documents, with the reason (ARCHITECTURE section 6).

Every document that states a field casts a vote; votes that say the same thing (allowing for OCR
noise) are pooled. The value most documents support wins, and ties go to the more trusted source
(discharge summary before bill before ID card). Every candidate is kept, so the workbench can show
what each document said. Reasons name document types, never the values (no PII in reasons).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from claims_core.checks import Problem, ProblemCode, check_page, total_in_doubt
from claims_core.contract import EVAL_RESULT_FIELDS, DocType
from claims_core.fields import NUMBERS, Kind, same_value
from claims_core.merge import AGREED
from claims_core.normalise import split_diagnosis
from claims_core.policy import inr
from claims_core.readings import Method, PageReading

# Sources per claim field, most trusted first: (document type, field on that document).
FIELD_SOURCES: dict[str, tuple[tuple[DocType, str], ...]] = {
    "patient_name": (
        (DocType.DISCHARGE_SUMMARY, "patient_name"),
        (DocType.BILL, "patient_name"),
        (DocType.ID_CARD, "member_name"),
        (DocType.LAB_REPORT, "patient_name"),
        (DocType.PRESCRIPTION, "patient_name"),
    ),
    "admission_date": (
        (DocType.DISCHARGE_SUMMARY, "admission_date"),
        (DocType.BILL, "admission_date"),
    ),
    "discharge_date": (
        (DocType.DISCHARGE_SUMMARY, "discharge_date"),
        (DocType.BILL, "discharge_date"),
    ),
    "diagnosis": ((DocType.DISCHARGE_SUMMARY, "diagnosis"),),
    "policy_number": ((DocType.BILL, "policy_number"), (DocType.ID_CARD, "policy_number")),
    # What adjudication needs besides the brief's five fields (Phase 2).
    "plan": ((DocType.ID_CARD, "plan"),),
    "sum_insured": ((DocType.ID_CARD, "sum_insured"),),
    "date_of_birth": ((DocType.ID_CARD, "dob"),),
    "age": ((DocType.DISCHARGE_SUMMARY, "age"), (DocType.BILL, "age")),
    "procedure": ((DocType.DISCHARGE_SUMMARY, "procedure"),),
    "hospital": ((DocType.BILL, "hospital"), (DocType.DISCHARGE_SUMMARY, "hospital")),
    "day_care": ((DocType.DISCHARGE_SUMMARY, "day_care"),),
}
FIELD_KINDS = {
    "patient_name": Kind.NAME,
    "admission_date": Kind.DATE,
    "discharge_date": Kind.DATE,
    "diagnosis": Kind.DIAGNOSIS,
    "policy_number": Kind.CODE,
    "plan": Kind.TEXT,
    "sum_insured": Kind.AMOUNT,
    "date_of_birth": Kind.DATE,
    "age": Kind.INTEGER,
    "procedure": Kind.TEXT,
    "hospital": Kind.TEXT,
    "day_care": Kind.TEXT,
}
DOC_NAMES = {
    DocType.BILL: "bill",
    DocType.DISCHARGE_SUMMARY: "discharge summary",
    DocType.PRESCRIPTION: "prescription",
    DocType.ID_CARD: "ID card",
    DocType.LAB_REPORT: "lab report",
    DocType.OTHER: "other page",
}


@dataclass(frozen=True)
class Candidate:
    value: str
    page_id: str
    doc_type: DocType
    rank: int  # position of its source in FIELD_SOURCES; 0 is the most trusted
    confidence: float
    source: str  # the field on that page


@dataclass(frozen=True)
class ResolvedField:
    name: str
    value: str | None
    page_id: str | None  # the page the chosen value was read from
    confidence: float
    reason: str
    candidates: tuple[Candidate, ...] = ()
    source: str | None = None  # the field on that page, so the workbench can highlight it


@dataclass(frozen=True)
class ClaimFacts:
    fields: Mapping[str, ResolvedField]
    bills: tuple[PageReading, ...]  # one copy of each distinct bill
    duplicates: Mapping[str, str] = field(default_factory=dict)  # page id -> page it repeats
    problems: tuple[Problem, ...] = ()

    def value(self, name: str) -> str | None:
        resolved = self.fields.get(name)
        return resolved.value if resolved else None


def resolve_claim(readings: Sequence[PageReading]) -> ClaimFacts:
    bills, duplicates, problems = dedupe_bills(readings)
    kept = [r for r in readings if r.page_id not in duplicates]
    fields = {name: vote(name, kept) for name in FIELD_SOURCES}
    if fields["day_care"].value is None:  # most summaries do not say it, and nothing is missing
        del fields["day_care"]
    fields["discharge_date"] = _consistent_discharge(fields, bills)
    fields["diagnosis"], fields["icd10"] = _split_diagnosis(fields["diagnosis"])
    fields["total_billed"] = total_billed(bills)
    for reading in kept:
        problems.extend(check_page(reading))
    problems += [
        Problem(ProblemCode.MISSING_FIELD, None, f"{name} is on no document")
        for name in EVAL_RESULT_FIELDS
        if fields[name].value is None
    ]
    return ClaimFacts(fields, tuple(bills), duplicates, tuple(problems))


def vote(name: str, readings: Sequence[PageReading]) -> ResolvedField:
    kind = FIELD_KINDS[name]
    candidates = sorted(
        (c for r in readings for c in _candidates(name, r)), key=lambda c: (c.rank, -c.confidence)
    )
    if not candidates:
        return ResolvedField(name, None, None, 0.0, "not found on any document")
    clusters: list[list[Candidate]] = []
    for candidate in candidates:
        cluster = next((c for c in clusters if same_value(kind, c[0].value, candidate.value)), None)
        if cluster is None:
            clusters.append([candidate])
        else:
            cluster.append(candidate)
    best = max(clusters, key=lambda c: (len({x.page_id for x in c}), -c[0].rank))
    chosen = best[0]
    confidence = chosen.confidence if len(clusters) == 1 else min(chosen.confidence, 0.6)
    if kind in NUMBERS:
        confidence = min([confidence, *_in_the_same_hand(best, readings)])
    return ResolvedField(
        name, chosen.value, chosen.page_id, confidence, _reason(best, clusters), tuple(candidates),
        chosen.source,
    )  # fmt: skip


def _in_the_same_hand(best: list[Candidate], readings: Sequence[PageReading]) -> list[float]:
    """How sure each page in Hindi is of the chosen number, if that comes from such a page. The same
    two models read them all, so they can misread a hand alike on each: a number that is in doubt on
    one page is not made sure by the next (ADR-0017)."""
    in_hindi = {reading.page_id for reading in readings if reading.in_hindi}
    if best[0].page_id not in in_hindi:
        return []
    return [candidate.confidence for candidate in best if candidate.page_id in in_hindi]


def _candidates(name: str, reading: PageReading) -> list[Candidate]:
    found: list[Candidate] = []
    for rank, (doc_type, source) in enumerate(FIELD_SOURCES[name]):
        value = reading.fields.get(source) if reading.doc_type is doc_type else None
        if value is not None and value.value is not None:
            found.append(
                Candidate(value.value, reading.page_id, doc_type, rank, value.confidence, source)
            )
    return found


def _reason(best: list[Candidate], clusters: list[list[Candidate]]) -> str:
    source = DOC_NAMES[best[0].doc_type]
    if len(clusters) == 1:
        others = sorted({DOC_NAMES[c.doc_type] for c in best[1:]} - {source})
        return f"from the {source}" + (f"; also on the {', '.join(others)}" if others else "")
    total = sum(len(c) for c in clusters)
    differ = sorted({DOC_NAMES[c.doc_type] for cl in clusters if cl is not best for c in cl})
    return (
        f"documents disagree: the value on {len(best)} of {total} documents, read from the "
        f"{source}; differs on: {', '.join(differ)}"
    )


def dedupe_bills(
    readings: Sequence[PageReading],
) -> tuple[list[PageReading], dict[str, str], list[Problem]]:
    """Copies of one bill (same bill number) count once: the most self-consistent copy is kept."""
    groups: dict[str, list[PageReading]] = {}
    for reading in readings:
        if reading.doc_type is DocType.BILL:
            groups.setdefault(reading.value("bill_no") or reading.page_id, []).append(reading)
    bills: list[PageReading] = []
    duplicates: dict[str, str] = {}
    problems: list[Problem] = []
    for copies in groups.values():
        primary = max(copies, key=_bill_quality)
        bills.append(primary)
        for copy in copies:
            if copy is primary:
                continue
            duplicates[copy.page_id] = primary.page_id
            if copy.line_sum() != primary.line_sum():
                kept, other = inr(primary.line_sum()), inr(copy.line_sum())
                detail = f"one copy adds up to {kept}, the other to {other}"
                problems.append(Problem(ProblemCode.DUPLICATE_BILL_DIFFERS, copy.page_id, detail))
    return bills, duplicates, problems


def _bill_quality(bill: PageReading) -> tuple[bool, float]:
    items = bill.line_items
    return _adds_up(bill), sum(i.confidence for i in items) / len(items) if items else 0.0


def _adds_up(bill: PageReading) -> bool:
    printed = bill.value("printed_total")
    return printed is not None and bill.line_sum() == Decimal(printed)


def _bill_confidence(bill: PageReading) -> float:
    """Lines that add up to the printed total were read right, even one that OCR read otherwise. But
    OCR must have read that total too: a model can make a bill add up that does not."""
    total = bill.fields.get("printed_total")
    if _adds_up(bill) and total is not None and total.method is Method.AGREED:
        return AGREED
    return min((item.confidence for item in bill.line_items), default=0.5)


def _about_total(bill: PageReading, printed: str) -> str:
    if total_in_doubt(bill):
        return "the printed total could not be read for certain"
    if _adds_up(bill):
        return "the printed total agrees"
    return f"the printed total differs: {inr(Decimal(printed))}"


def total_billed(bills: Sequence[PageReading]) -> ResolvedField:
    """The sum of the bills' line items. A different printed total is evidence, not the amount."""
    if not bills:
        return ResolvedField("total_billed", None, None, 0.0, "no bill found")
    total, notes = Decimal(0), []
    for bill in bills:
        line_sum, printed = bill.line_sum(), bill.value("printed_total")
        if line_sum is not None:
            total += line_sum
            if printed is not None:
                notes.append(_about_total(bill, printed))
        elif printed is not None:
            total += Decimal(printed)
            notes.append("lines unreadable, so the printed total is used")
        else:
            return ResolvedField("total_billed", None, bill.page_id, 0.0, "bill amounts unreadable")
    where = "the bill" if len(bills) == 1 else f"{len(bills)} bills"
    reason = f"sum of the lines on {where}" + "".join(f"; {note}" for note in notes)
    return ResolvedField(
        "total_billed", str(total), bills[0].page_id, min(map(_bill_confidence, bills)), reason,
        source="printed_total",
    )  # fmt: skip


def _consistent_discharge(
    fields: Mapping[str, ResolvedField], bills: Sequence[PageReading]
) -> ResolvedField:
    """If the documents put discharge before admission, admission plus room days recovers it."""
    admitted, discharged = fields["admission_date"], fields["discharge_date"]
    if not (admitted.value and discharged.value and discharged.value < admitted.value):
        return discharged
    days = next((b.value("room_days") for b in bills if b.value("room_days")), None)
    if days is None:
        return ResolvedField(
            "discharge_date", discharged.value, discharged.page_id, 0.3,
            "discharge is before admission and no room days are printed to recover it",
            discharged.candidates, discharged.source,
        )  # fmt: skip
    recovered = date.fromisoformat(admitted.value) + timedelta(days=int(days))
    reason = (
        "the documents put discharge before admission; the date is the admission date plus the "
        f"room days on the bill ({days})"
    )
    page = next(b.page_id for b in bills if b.value("room_days"))
    return ResolvedField(
        "discharge_date", recovered.isoformat(), page, 0.6, reason, discharged.candidates,
        "room_days",
    )  # fmt: skip


def _split_diagnosis(resolved: ResolvedField) -> tuple[ResolvedField, ResolvedField]:
    """'Dengue fever (A90)' -> diagnosis 'Dengue fever' and icd10 'A90'."""
    if resolved.value is None:
        return resolved, ResolvedField("icd10", None, None, 0.0, "no diagnosis found")
    name, code = split_diagnosis(resolved.value)
    diagnosis = ResolvedField(
        "diagnosis", name, resolved.page_id, resolved.confidence, resolved.reason,
        resolved.candidates, resolved.source,
    )  # fmt: skip
    icd = ResolvedField(
        "icd10", code, resolved.page_id, resolved.confidence if code else 0.0,
        "code printed after the diagnosis" if code else "no code printed",
        source=resolved.source,
    )  # fmt: skip
    return diagnosis, icd
