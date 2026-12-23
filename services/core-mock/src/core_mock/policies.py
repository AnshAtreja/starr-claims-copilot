"""The policies the mock knows: two made-up members, or a JSON file of more.

`make seed` writes such a file for the claims pack into data/work/ (never committed), so the
pack's claims can be looked up locally."""

import json
from pathlib import Path

from core_mock.system import Policy

ELEMENTS = (
    "PolicyNumber", "Plan", "MemberName", "Age", "Gender", "DateOfBirth", "SumInsured",
    "FirstPolicyStartDate",
)  # fmt: skip

_ROWS = (
    ("STH2409318", "SMART", "Asha Bhide", "41", "F", "1985-03-14", "1000000",
     "2021-04-01"),
    ("STH2407160", "SENIOR", "Kishor Bhosale", "67", "M", "1959-08-02", "500000",
     "2026-01-15"),
)  # fmt: skip
MADE_UP: dict[str, Policy] = {row[0]: dict(zip(ELEMENTS, row, strict=True)) for row in _ROWS}


def load_policies(path: Path | None) -> dict[str, Policy]:
    """The made-up members and, when there is a file, its policies too."""
    if path is None or not path.is_file():
        return dict(MADE_UP)
    policies: list[Policy] = json.loads(path.read_text(encoding="utf-8"))
    return MADE_UP | {policy["PolicyNumber"]: policy for policy in policies}
