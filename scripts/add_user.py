"""Add somebody who may sign in to the workbench. Asks for their password; it is never an argument,
so it does not end up in the shell's history.

    uv run python scripts/add_user.py asha "Asha Bhide" --role officer
"""

import argparse
import asyncio
import getpass
import sys

from claims_core.review import Role
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.db.users_repo import add_user
from claims_infra.settings import Settings

MIN_PASSWORD = 12


async def add(username: str, name: str, role: Role, password: str) -> bool:
    pool = await open_pool(Settings().database_url, max_size=1)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
            return await add_user(conn, username, name, role, password)
    finally:
        await pool.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("username")
    parser.add_argument("name", help="as colleagues see it, in the queue and the audit trail")
    parser.add_argument("--role", type=Role, choices=list(Role), default=Role.OFFICER)
    args = parser.parse_args()
    password = getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD:
        print(f"At least {MIN_PASSWORD} characters, please", file=sys.stderr)
        return 1
    if getpass.getpass("Again: ") != password:
        print("The two are not the same", file=sys.stderr)
        return 1
    if not asyncio.run(add(args.username, args.name, args.role, password)):
        print("That username is taken", file=sys.stderr)
        return 1
    print(f"{args.username} can sign in as {args.role.value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
