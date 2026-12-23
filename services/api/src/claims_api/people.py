"""Who may use the workbench: add somebody, give them a new password, block them, list everyone.

    python -m claims_api.people add meera "Meera Rao" --role supervisor        (`make user`)
    python -m claims_api.people password meera
    python -m claims_api.people block meera
    python -m claims_api.people unblock meera
    python -m claims_api.people list

A command for whoever runs the server, not a screen: no login page then leads to the right to
create accounts, and nobody who approves payments has it (ADR-0011). Every change is in the audit
log. A password is asked for and is never an argument, so it stays out of the shell's history.
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence

from claims_core.review import Role
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.db.users_repo import Conn, add_user, list_users, set_blocked, set_password
from claims_infra.settings import Settings

MIN_PASSWORD = 12
ACTOR = "operator"  # in the audit log: whoever has the server's command line


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    password = _new_password() if args.command in ("add", "password") else ""
    done, said = asyncio.run(_run(args, password))
    print(said, file=sys.stdout if done else sys.stderr)
    return 0 if done else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="people", description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="let somebody sign in")
    add.add_argument("username")
    add.add_argument("name", help="as colleagues see it, in the queue and the audit trail")
    add.add_argument("--role", type=Role, choices=list(Role), default=Role.OFFICER)
    for command, does in (
        ("password", "give somebody a new password; they are signed out"),
        ("block", "sign somebody out and keep them out"),
        ("unblock", "let somebody back in"),
    ):
        commands.add_parser(command, help=does).add_argument("username")
    commands.add_parser("list", help="everybody with an account")
    return parser


def _new_password() -> str:
    password = getpass.getpass("New password: ")
    if len(password) < MIN_PASSWORD:
        sys.exit(f"At least {MIN_PASSWORD} characters, please")
    if getpass.getpass("Again: ") != password:
        sys.exit("The two are not the same")
    return password


async def _run(args: argparse.Namespace, password: str) -> tuple[bool, str]:
    pool = await open_pool(Settings().database_url, max_size=1)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
            return await _do(conn, args, password)
    finally:
        await pool.close()


async def _do(conn: Conn, args: argparse.Namespace, password: str) -> tuple[bool, str]:
    """Whether it worked, and what to tell the person at the command line."""
    if args.command == "list":
        return True, await _everybody(conn)
    if args.command == "add":
        added = await add_user(conn, args.username, args.name, args.role, password, actor=ACTOR)
        return added, f"{args.username} can sign in" if added else "That username is taken"
    if args.command == "password":
        found = await set_password(conn, args.username, password, actor=ACTOR)
        said = f"{args.username} has a new password"
    else:
        blocked = args.command == "block"
        found = await set_blocked(conn, args.username, blocked, actor=ACTOR)
        said = f"{args.username} {'is locked out' if blocked else 'can sign in again'}"
    return found, said if found else "Nobody has that username"


async def _everybody(conn: Conn) -> str:
    lines = [
        f"{a.user.username:<16}{a.user.role.value:<12}{a.user.name}"
        + (f"  (blocked on {a.blocked_at:%d %b %Y})" if a.blocked_at else "")
        for a in await list_users(conn)
    ]
    return "\n".join(lines) or "Nobody yet"


if __name__ == "__main__":
    sys.exit(main())
