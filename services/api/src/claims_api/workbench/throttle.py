"""Slows down password guessing: after too many wrong passwords for one name, sign-in waits."""

from collections.abc import Callable
from time import monotonic

ATTEMPTS = 10
WINDOW_S = 300.0


class Throttle:
    """Counts failures per name in this process's memory; the pilot runs one API process."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        self._clock = clock
        self._failures: dict[str, list[float]] = {}

    def blocked(self, name: str) -> bool:
        return len(self._recent(name)) >= ATTEMPTS

    def failed(self, name: str) -> None:
        now = self._clock()
        self._failures = {k: v for k, v in self._failures.items() if now - v[-1] < WINDOW_S}
        self._failures[name] = [*self._recent(name), now]

    def _recent(self, name: str) -> list[float]:
        oldest = self._clock() - WINDOW_S
        return [at for at in self._failures.get(name, []) if at > oldest]
