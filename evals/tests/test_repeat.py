"""make eval-check: the reports on made-up claims, made again and held against the repo's."""

import shutil
from pathlib import Path

import pytest

from claims_evals import repeat
from claims_evals.options import REPORTS
from claims_evals.repeat import MADE_UP, difference, newest


def test_every_report_on_made_up_claims_is_one_that_is_made_again() -> None:
    names = {path.stem[len("2026-12-25-") :] for path in REPORTS.glob("*.md")}
    assert names - set(MADE_UP) == {"claims", "fields"}  # these two need the claims pack


def test_the_newest_report_counts(tmp_path: Path) -> None:
    for name in ("2026-12-22-chat", "2027-01-05-chat", "2027-02-01-chat-unseen"):
        (tmp_path / f"{name}.md").touch()
    assert newest("chat", tmp_path).name == "2027-01-05-chat.md"


def test_only_what_is_not_the_same_is_shown(tmp_path: Path) -> None:
    committed = newest("wording")
    kept = tmp_path / "reports"
    kept.mkdir()
    shutil.copy(committed, kept)
    assert difference("wording", tmp_path / "one", kept) == []

    text = committed.read_text()
    old = next(line for line in text.splitlines() if line.startswith("| bill line |"))
    (kept / committed.name).write_text(text.replace(old, "| bill line | another result |"))
    changed = [line for line in difference("wording", tmp_path / "two", kept) if line[:2] != "@@"]
    assert changed[2:] == ["-| bill line | another result |", f"+{old}"]


def test_an_eval_that_cannot_run_is_no_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(MADE_UP, "wording", ("wording", "--config", "nonsense"))
    monkeypatch.setattr(repeat, "MADE_UP", {"wording": MADE_UP["wording"]})
    assert "bad configuration" in "\n".join(difference("wording", tmp_path))
    assert repeat.main() == 1
