"""make eval-change: made-up claims for the client's change request CR-001, before and after."""

import asyncio
import shutil
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from claims_core.contract import ClaimType, Decision
from claims_core.decision import Outcome
from claims_evals.bad_photo import photographed
from claims_evals.budget import SpendGuard
from claims_evals.change_cases import Case, Tried, load_change
from claims_evals.change_request import main, run_case, run_cases, without
from claims_evals.configs import OCR_ONLY, RULESETS, CallCollector, build_deps
from claims_evals.papers import draw_claim
from claims_evals.report_change import write_report
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_worker.context import Deps

CHANGE, BOOK = load_change(), load_rulebook(RULESETS)


def ocr_only() -> Deps:
    return build_deps(OCR_ONLY, Settings(_env_file=None), CallCollector(), allow_spend=False)


def test_before_is_the_rulebook_without_what_the_change_added() -> None:
    assert CHANGE.adds <= {ruleset.version for ruleset in BOOK.rulesets}  # a typo removes nothing
    old = without(BOOK, CHANGE.adds)
    for case in CHANGE.claims:
        ruleset = old.ruleset(case.plan, case.admitted)
        assert ruleset is not None
        assert ruleset.version == f"{case.plan}-2026.1"


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract is not installed")
def test_every_made_up_claim_ends_as_worked_out_by_hand() -> None:
    """From the drawn papers to the decision. CI has no claims pack, so this is the one eval that
    runs at every push."""

    async def run_all() -> list[Outcome | None]:
        deps = ocr_only()
        return [await run_case(case, deps) for case in CHANGE.claims]

    tried = [
        Tried(case, None, got)
        for case, got in zip(CHANGE.claims, asyncio.run(run_all()), strict=True)
    ]
    assert [(one.case.id, one.after) for one in tried if not one.right] == []


def test_a_bad_photo_shows_the_same_paper_under_its_own_name() -> None:
    files = draw_claim(CHANGE.claims[0], "Family Floater")
    photos = photographed("DAY-1", files)
    assert [photo.name for photo in photos] == ["bill.jpg", "summary.jpg", "card.jpg"]
    assert photos == photographed("DAY-1", files)  # the same photo every time
    assert all(photo.data != file.data for photo, file in zip(photos, files, strict=True))


def test_nothing_more_is_tried_once_the_money_is_spent() -> None:
    guard = SpendGuard(Decimal(0), dearest_claim_usd=Decimal("0.01"))
    tried = asyncio.run(run_cases(CHANGE, ocr_only(), guard, CallCollector()))
    assert len(tried) == len(CHANGE.claims)
    assert {(one.before, one.after, one.right) for one in tried} == {(None, None, False)}


def test_a_paid_run_needs_a_budget() -> None:
    with pytest.raises(SystemExit):
        main(["--config", "default", "--allow-spend"])


def test_the_report_counts_and_points_out_what_is_not_as_it_should_be(tmp_path: Path) -> None:
    case: Case = CHANGE.claims[0]
    right = Outcome(Decision.APPROVE, case.expect.payable, ("As drafted",), (), ClaimType.DAYCARE)
    wrong = replace(right, payable=Decimal(43000))
    tried = [Tried(case, wrong, right), Tried(case, None, wrong)]
    path = write_report(CHANGE, tried, tmp_path, date(2026, 12, 24), OCR_ONLY)
    text = path.read_text()
    assert path.name == "2026-12-24-cr-001.md"
    assert "clean prints" in text
    assert "| Before | 1/2 | 0/2 | not said |" in text
    assert "| After | 2/2 | 1/2 | 2/2 |" in text
    assert "approve, INR 43,000 | as it should be |" in text
    assert "no answer | **daycare, approve, INR 43,000** |" in text


def test_the_report_on_bad_photos_says_so_and_has_a_name_of_its_own(tmp_path: Path) -> None:
    path = write_report(CHANGE, [], tmp_path, date(2026, 12, 27), "default", bad_photos=True)
    text = path.read_text()
    assert path.name == "2026-12-27-cr-001-bad-photos-default.md"
    assert "bad phone photos" in text
    assert "clean prints" not in text
    assert 'make eval-change ARGS="--bad-photos --config default"' in text
