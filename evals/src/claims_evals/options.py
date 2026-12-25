"""The options that every eval has, and where its report goes."""

import argparse
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

from claims_evals.dataset import ROOT, today

REPORTS = ROOT / "evals" / "reports"


def parse(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> argparse.Namespace:
    """Free unless told otherwise, and then with a cap."""
    parser.add_argument(
        "--allow-spend", action="store_true", help="call models for unrecorded replies"
    )
    parser.add_argument(
        "--max-spend-inr", type=Decimal, help="required with --allow-spend: the run's budget in ₹"
    )
    parser.add_argument(
        "--date", type=date.fromisoformat, default=today(),
        help="the report's date, if not today: the models' prices of that day count",
    )  # fmt: skip
    parser.add_argument("--out", type=Path, help="the report's folder, if not the usual one")
    args = parser.parse_args(argv)
    if args.allow_spend and args.max_spend_inr is None:
        parser.error("--allow-spend needs --max-spend-inr: a paid run always has a budget")
    return args


def shown(path: Path) -> Path:
    """The path as one would type it in the repo."""
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
