"""The fraud detectors, one module each (ARCHITECTURE section 8). Every detector has a stable
code from the brief, a version stored with each signal, and evidence an officer can open.
Adding one is a new module and a line here."""

from collections.abc import Callable, Iterator

from claims_core.fraud import duplicate_bill, impossible_dates, name_age_mismatch, total_mismatch
from claims_core.fraud.case import Case
from claims_core.signals import Signal

type Detector = Callable[[Case], Iterator[Signal]]

DETECTORS: tuple[Detector, ...] = (
    duplicate_bill.detect,
    impossible_dates.detect,
    total_mismatch.detect,
    name_age_mismatch.detect,
)


def detect(case: Case) -> tuple[Signal, ...]:
    return tuple(signal for detector in DETECTORS for signal in detector(case))
