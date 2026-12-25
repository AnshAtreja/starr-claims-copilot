"""Repeating an eval: free and without a key, from the answers recorded earlier."""

import asyncio
from pathlib import Path

import pytest

from claims_evals.budget import SpendGuard
from claims_evals.configs import MADE_UP_ANSWERS, OCR_ONLY, CallCollector, build_deps, gateway_for
from claims_evals.results import NOT_TRIED
from claims_evals.run import BOTH, pick_configs
from claims_evals.wording import load_cases, run_cases
from claims_infra.settings import Settings


def test_the_repo_holds_the_answers_to_the_made_up_wording() -> None:
    """No key and no network. When a prompt or a route changes, its answers have to be recorded
    again: make eval-wording ARGS="--allow-spend --max-spend-inr 5", then commit evals/recorded/."""
    collector = CallCollector()
    deps = build_deps(
        "default", Settings(_env_file=None), collector, allow_spend=False, answers=MADE_UP_ANSWERS
    )
    tried = asyncio.run(run_cases(load_cases(), deps, SpendGuard(None), collector))
    assert [one.wording for one in tried if one.score == NOT_TRIED] == []
    assert {call.outcome for call in collector.calls} == {"cache_hit"}


def test_a_paid_run_without_a_key_says_what_is_missing() -> None:
    with pytest.raises(SystemExit, match="GEMINI_API_KEY is not set"):
        gateway_for("default", Settings(_env_file=None), CallCollector(), allow_spend=True)


def test_models_are_scored_with_a_budget_or_with_the_answers_they_gave_earlier(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nowhere = tmp_path / "llm-cache"
    assert pick_configs(None, allow_spend=True, answers=nowhere) == BOTH
    assert pick_configs(None, allow_spend=False, answers=tmp_path) == BOTH
    assert capsys.readouterr().out == ""
    assert pick_configs(None, allow_spend=False, answers=nowhere) == [OCR_ONLY]
    assert pick_configs(["default"], allow_spend=False, answers=nowhere) == []
    assert "--allow-spend --max-spend-inr" in capsys.readouterr().out
