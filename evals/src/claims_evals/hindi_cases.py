"""The made-up claims whose papers are in Hindi, and how much of their pages was read right."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import ClassVar, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from claims_core.contract import ClaimType, Decision, FraudFlag
from claims_core.fields import Kind
from claims_core.hindi.names import can_be_one, same_name
from claims_core.hindi.script import HINDI, fold, plain
from claims_core.member import age_on
from claims_core.merge import NEEDS_A_LOOK_BELOW
from claims_core.normalise import code_key
from claims_core.readings import LineItem, PageReading
from claims_evals.bad_photo import as_bad_photo
from claims_evals.chat_cases import OR, has
from claims_evals.dataset import ROOT
from claims_evals.papers import Papers, draw_claim
from claims_infra.llm.gateway import LlmCall
from claims_worker.context import ClaimFile, ClaimRun, Page

LABELS = ROOT / "evals" / "labels"
_WORD = re.compile(f"[0-9a-z{HINDI}]+")

type Side = Literal["bill", "summary"]


class Expected(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: Decision
    payable: Decimal
    claim_type: ClaimType = ClaimType.INPATIENT
    flags: frozenset[FraudFlag] = frozenset()


class Case(Papers):
    labels: ClassVar[Path] = LABELS / "hindi.yaml"  # the pictures lie in the folder of its name

    tries: str
    plan: str
    network: bool | None = None
    written: dict[Side, tuple[str, ...]]  # the pages in Hindi, line by line
    instead: dict[str, str] = Field(default={})
    expect: Expected
    worked_out: str

    def files(self, plan_name: str) -> list[ClaimFile]:
        """The pages in Hindi are pictures that lie beside the labels. The others are drawn here."""
        names = {f"{side}.png": side for side in self.written}
        return [
            ClaimFile(file.name, self.photo(names[file.name]))
            if file.name in names else file
            for file in draw_claim(self, plan_name)
        ]  # fmt: skip

    def picture(self, side: str) -> Path:
        return self.labels.with_suffix("") / f"{self.id}-{side}.jpg"

    def photo(self, side: str) -> bytes:
        return self.picture(side).read_bytes()

    def says(self, side: Side) -> dict[str, str]:
        """What stands on a page in Hindi, as the values that the rules work on."""
        says = {
            "hospital": self.hospital, "patient_name": self.patient,
            "age": str(age_on(self.born, self.admitted)),
            "admission_date": self.admitted.isoformat(),
            "discharge_date": self.discharged.isoformat(),
        }  # fmt: skip
        if side == "summary":
            says |= {"diagnosis": self.diagnosis, "procedure": self.procedure}
        else:
            total = sum(amount for _, amount in self.bill)
            says |= {"policy_number": code_key(self.policy_number), "printed_total": str(total)}
            says |= {"bill_date": self.discharged.isoformat()}
            if self.room:
                says |= {"room_rate": str(self.room.rate), "room_days": str(self.room.days)}
        return says | {name: value for name, value in self.instead.items() if name in says}


class BadlyPhotographed(Case):
    """The same claim, but the pages in Hindi are hard to read."""

    def photo(self, side: str) -> bytes:
        return as_bad_photo(super().photo(side), f"{self.id}-{side}")


class InOtherHands(Case):
    """Six more claims, each written in a hand of its own."""

    labels = LABELS / "hindi-hands.yaml"


@dataclass(frozen=True)
class Tried:
    case: Case
    before: ClaimRun | None  # without the stage for Hindi; None: not run, or not finished
    after: ClaimRun | None
    calls: tuple[LlmCall, ...] = ()  # those of `after`

    def pages(self) -> dict[Side, Page]:
        """The pages in Hindi, as they were read in the end."""
        found = self.after.pages if self.after else []
        by_name = {Path(page.file_name).stem: page for page in found}
        return {side: by_name[side] for side in self.case.written if side in by_name}


@dataclass(frozen=True)
class Value:
    """One value of a page: what it should be, and what an officer would see."""

    name: str
    wanted: str
    got: str | None
    right: bool
    sure: bool  # shown without asking to compare it with the page; False if nothing was found


def load_cases(kind: type[Case] = Case) -> tuple[Case, ...]:
    labels = yaml.safe_load(kind.labels.read_text(encoding="utf-8"))
    return tuple(kind.model_validate(claim) for claim in labels["claims"])


def compare(case: Case, side: Side, reading: PageReading) -> list[Value]:
    values = []
    for name, wanted in case.says(side).items():
        found = reading.fields.get(name)
        got, sure = (found.value, _sure(found.confidence)) if found else (None, False)
        values.append(Value(name, wanted, got, _is_right(name, wanted, got), sure))
    if side == "bill":
        values += _lines(case.bill, reading.line_items)
    return values


def _is_right(name: str, wanted: str, got: str | None) -> bool:
    if got is None:
        return False
    if name == "hospital":
        return can_be_one(wanted, got)
    if name == "patient_name":
        return same_name(wanted, got)
    if name in ("diagnosis", "procedure"):
        return _says(got, wanted)
    return got == wanted


def _lines(bill: Sequence[tuple[str, int]], items: Sequence[LineItem]) -> Iterator[Value]:
    """Each line of the bill beside the one that was read for it: with its words and its amount,
    or else with its words, or else with its amount."""
    left = list(items)
    for words, amount in bill:
        fit = [(_says(item.description, words), item.amount == amount) for item in left]
        wanted, best = f"{words}, {amount}", max(fit, default=(False, False))
        if not any(best):
            yield Value("bill line", wanted, None, right=False, sure=False)
            continue
        item = left.pop(fit.index(best))
        yield Value("bill line", wanted, _shown(item), all(best), _sure(item.confidence))
    for item in left:
        yield Value("bill line", "no such line", _shown(item), False, _sure(item.confidence))


def _shown(item: LineItem) -> str:
    return f"{item.description}, {item.amount}"


def _says(text: str, wanted: str) -> bool:
    return all(any(has(text, word) for word in item.split(OR)) for item in wanted.split(", "))


def _sure(confidence: float) -> bool:
    return confidence >= NEEDS_A_LOOK_BELOW


def copied(case: Case, side: Side, reading: PageReading) -> tuple[int, int]:
    """How many words of the page the second model copied letter by letter, and how many it has."""
    on_the_page = _words(line.replace("|", " ") for line in case.written[side])
    read = _words(line.written for line in reading.lines)
    return (on_the_page & read).total(), on_the_page.total()


def _words(lines: Iterable[str]) -> Counter[str]:
    return Counter(word for line in lines for word in _WORD.findall(fold(plain(Kind.TEXT, line))))
