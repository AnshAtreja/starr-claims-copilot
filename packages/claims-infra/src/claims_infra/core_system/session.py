"""One login to the core, shared by every call this process makes.

The core ends a session after 5 minutes or 25 calls. Ours is replaced a little before either, so a
normal call never meets an expired one. Callers that need a new session at the same moment wait
for a single login instead of each making its own.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

MAX_CALLS = 20  # of the core's 25, with room for a Login that counts as a call
MAX_AGE_S = 270.0  # of the core's 300, with room for the slowest call


class SessionManager:
    def __init__(
        self, login: Callable[[], Awaitable[str]], *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._login, self._clock = login, clock
        self._lock = asyncio.Lock()
        self._token: str | None = None
        self._opened_at, self._calls = 0.0, 0

    async def token(self) -> str:
        """A token for one call."""
        async with self._lock:
            if self._token is None or self._worn_out():
                self._token = None
                self._opened_at, self._calls = self._clock(), 0  # the age counts from the request
                self._token = await self._login()
            self._calls += 1
            return self._token

    def expired(self, token: str) -> None:
        """The core refused this token. Ignored when another call has already replaced it."""
        if self._token == token:
            self._token = None

    def _worn_out(self) -> bool:
        return self._calls >= MAX_CALLS or self._clock() - self._opened_at >= MAX_AGE_S
