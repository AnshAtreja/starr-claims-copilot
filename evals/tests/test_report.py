"""The claims report: which core system was asked, and the claims that a clause rejects."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from claims_core.adjudication import Adjudication, Finding, FindingKind
from claims_core.contract import Decision
from claims_core.decision import Outcome
from claims_evals.report import write_report
from claims_evals.results import ClaimOutcome, ConfigResult, Rejection
from claims_evals.run import BOTH, command, rejection
from claims_evals.score import FlagOutcome
from claims_worker.context import ClaimRun

TODAY = date(2026, 12, 22)


def result(*rejections: Rejection | None) -> ConfigResult:
    claims = [
        ClaimOutcome(f"CLM-T{n}", [], None, FlagOutcome(f"CLM-T{n}", frozenset(), frozenset()),
                     [], {}, None, rejection=one)
        for n, one in enumerate(rejections, start=1)
    ]  # fmt: skip
    return ConfigResult("default", claims)


def written(tmp_path: Path, made: ConfigResult, *, core: str | None = None) -> tuple[str, str]:
    path = write_report([made], tmp_path, TODAY, Decimal(88), core=core, partial=False,
                        command="make eval")  # fmt: skip
    return path.name, path.read_text()


def test_rejected_claims_are_listed_with_what_they_would_have_paid(tmp_path: Path) -> None:
    hernia = Rejection("reject", ("3.2",), Decimal("108000.00"))
    doubtful = Rejection("query", ("3.1", "3.2"), Decimal(24000))
    _, text = written(tmp_path, result(hernia, None, doubtful))
    assert "| default | CLM-T1 | reject | 3.2 | INR 1,08,000 |" in text
    assert "| default | CLM-T3 | query | 3.1, 3.2 | INR 24,000 |" in text
    assert "| default | 2 in all | | | INR 1,32,000 |" in text
    assert "CLM-T2" not in text


def test_a_report_says_whether_waiting_periods_were_checked(tmp_path: Path) -> None:
    name, text = written(tmp_path, result(None))
    assert name == "2026-12-22-claims.md"
    assert "The core system was not asked" in text
    name, text = written(tmp_path, result(None), core="the mock core")
    assert name == "2026-12-22-claims-with-core.md"  # beside the other one, not over it
    assert "looked up in the mock core" in text


def test_a_report_names_the_command_that_gives_every_configuration_again(tmp_path: Path) -> None:
    _, text = written(tmp_path, result(None))
    assert "Reproduce with `make eval`." in text
    assert command(BOTH, "pack", core=False) == "make eval"
    assert command(["ocr-only"], "pack", core=False) == 'make eval ARGS="--config ocr-only"'
    two = command(["default", "extract=gemini:gemini-helium"], "gold", core=True)
    assert two == (
        'make eval ARGS="--config default --config extract=gemini:gemini-helium --claims gold '
        '--core"'
    )


def test_a_rejection_keeps_the_clause_and_the_amount_but_not_the_condition() -> None:
    found = Finding(FindingKind.REJECT, "SPECIFIC_WAITING_PERIOD", "3.2", "cataract, too early")
    note = Finding(FindingKind.NOTE, "INITIAL_WAITING_PERIOD", "3.1", "an accident")
    run = ClaimRun("CLM-T1", [])
    assert rejection(run) is None  # it did not finish
    run.adjudication = Adjudication("r", "t", (), (), Decimal(30000), Decimal(24000), (note, found))
    run.outcome = Outcome(Decision.REJECT, Decimal(0), ("cataract, too early",), ("3.2",))
    assert rejection(run) == Rejection("reject", ("3.2",), Decimal(24000))
