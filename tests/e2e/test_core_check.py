"""scripts/core_check.py against the mock: its verdicts, and that it shows no secret or person."""

import asyncio
import importlib.util
from pathlib import Path
from typing import Any

import httpx2
from pydantic import SecretStr

from claims_infra.core_system.client import Credentials
from claims_infra.core_system.factory import MOCK
from claims_infra.rulesets import load_rulebook

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("core_check", ROOT / "scripts" / "core_check.py")
assert _spec is not None
assert _spec.loader is not None
core_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(core_check)


def run(mock_core: Any, credentials: Credentials = MOCK, *, submit: bool = False) -> int:
    async def scenario() -> int:
        http = httpx2.AsyncClient(transport=mock_core.wire)
        book = load_rulebook(ROOT / "rulesets")
        check = core_check.CoreCheck(http, "http://core.test/core", credentials, book)
        problems: int = await check.run("STH2409318", submit=submit)
        return problems

    return asyncio.run(scenario())


def test_a_core_that_behaves_has_no_problems_and_nobody_can_be_recognised(
    mock_core, capsys
) -> None:
    assert run(mock_core, submit=True) == 0
    shown = capsys.readouterr().out
    assert "MemberName>aaaa aaaaa</" in shown
    assert "DateOfBirth>9999-99-99</" in shown
    assert "Plan>SMART</" in shown  # what we came to learn
    assert "POLICY_NOT_FOUND" in shown
    for secret in ("Asha", "Bhide", "1985", "STH2409318", *mock_core.system.sessions):
        assert secret not in shown
    ((made,),) = mock_core.system.submissions.values()  # one, although it was sent twice
    assert (made.decision, made.amount) == ("QUERY", 0)


def test_values_are_masked_however_the_core_writes_them() -> None:
    reply = '<a:MemberName xsi:type="s"><![CDATA[Asha Bhide]]></a:MemberName><age>41</age>'
    expected = '<a:MemberName xsi:type="s">aaaa aaaaa</a:MemberName><age>99</age>'
    assert core_check.masked(reply) == expected


def test_without_submit_nothing_is_written(mock_core) -> None:
    assert run(mock_core) == 0
    assert mock_core.system.submissions == {}


def test_a_wrong_password_is_named_and_not_shown(mock_core, capsys) -> None:
    assert run(mock_core, Credentials("mock", SecretStr("old-password"))) == 3
    shown = capsys.readouterr().out
    assert "login refused: INVALID_REQUEST" in shown
    assert "old-password" not in shown
