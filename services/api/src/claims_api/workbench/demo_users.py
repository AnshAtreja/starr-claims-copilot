"""Test accounts, created at start-up when SEED_DEMO_USERS is true (the README lists them).

Their passwords are public, so they belong only on an instance that holds made-up claims. For real
use, leave SEED_DEMO_USERS off and add people with `make user`.
"""

from claims_core.review import Role
from claims_infra.db.pool import Pool
from claims_infra.db.users_repo import add_user, find_user

DEMO_USERS = (
    ("asha", "Asha Bhide", Role.OFFICER, "starr-officer-1"),
    ("kiran", "Kiran Bhosale", Role.OFFICER, "starr-officer-2"),
    ("nisha", "Nisha Karve", Role.SUPERVISOR, "starr-supervisor"),
)


async def seed_demo_users(pool: Pool) -> None:
    async with pool.connection() as conn:
        for username, name, role, password in DEMO_USERS:
            if await find_user(conn, username) is None:  # hashing a password takes a moment
                await add_user(conn, username, name, role, password, actor="system:api")
