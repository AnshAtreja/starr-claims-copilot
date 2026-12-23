"""The command that manages accounts, run as an operator would run it."""

from collections.abc import Callable
from typing import Any

import pytest

from claims_api import people

PASSWORD = "a password of my own"

type Command = Callable[..., int]


@pytest.fixture
def command(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Command:
    """`command("add", "meera", ..., typed=[...])`: the exit code, with these passwords typed in."""
    monkeypatch.setenv("DATABASE_URL", database_url)

    def run(*argv: str, typed: tuple[str, ...] = (PASSWORD, PASSWORD)) -> int:
        answers = iter(typed)
        monkeypatch.setattr(people.getpass, "getpass", lambda _: next(answers))
        return people.main(argv)

    return run


def test_an_account_can_be_added_blocked_and_let_back_in(
    command: Command, workbench: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    def sign_in() -> int:
        body = {"username": "meera", "password": PASSWORD}
        return int(workbench.client.post("/api/session", json=body).status_code)

    assert command("add", "Meera", "Meera Rao", "--role", "supervisor") == 0
    assert sign_in() == 200
    assert workbench.client.get("/api/session").json()["role"] == "supervisor"

    assert command("block", "meera") == 0
    assert workbench.client.get("/api/session").status_code == 401  # out at once
    assert sign_in() == 401  # the same answer as for a wrong password

    capsys.readouterr()
    assert command("list") == 0
    (line,) = [row for row in capsys.readouterr().out.splitlines() if row.startswith("meera")]
    assert "supervisor" in line
    assert "blocked on" in line

    assert command("unblock", "meera") == 0
    assert sign_in() == 200


def test_every_change_is_in_the_audit_log_without_the_name(
    command: Command, workbench: Any
) -> None:
    command("add", "meera", "Meera Rao")
    command("password", "meera", typed=("another one, longer", "another one, longer"))
    command("block", "meera")
    events = workbench.rows("select * from audit_events where actor = 'operator' order by id")
    kinds = [event["event_type"] for event in events]
    assert kinds == ["user_added", "password_changed", "user_blocked"]
    assert "eera" not in str(events)


def test_a_name_that_is_taken_or_unknown_changes_nothing(command: Command, workbench: Any) -> None:
    assert command("add", "asha", "Somebody Else") == 1
    assert command("block", "nobody") == 1
    assert command("password", "nobody") == 1


@pytest.mark.parametrize("typed", [("short", "short"), (PASSWORD, "something else")])
def test_a_short_or_mistyped_password_is_refused(command: Command, typed: tuple[str, str]) -> None:
    with pytest.raises(SystemExit):
        command("add", "meera", "Meera Rao", typed=typed)
