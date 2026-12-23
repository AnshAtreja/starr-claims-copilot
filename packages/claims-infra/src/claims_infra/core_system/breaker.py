"""A circuit breaker: stop calling a core that is not answering.

Without it, every claim would wait out every timeout of a dead core. After `threshold` failures in
a row the circuit opens and calls fail at once. Every `cooldown_s` one call is let through to
look: its answer closes the circuit, its failure keeps it open.
"""

import time
from collections.abc import Callable


class CircuitBreaker:
    def __init__(
        self,
        *,
        threshold: int = 5,
        cooldown_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold, self._cooldown, self._clock = threshold, cooldown_s, clock
        self._failures = 0
        self._opened_at: float | None = None  # None: closed

    def allows_a_call(self) -> bool:
        if self._opened_at is None:
            return True
        if self._clock() - self._opened_at < self._cooldown:
            return False
        self._opened_at = self._clock()  # this caller looks; the others wait another cooldown
        return True

    def answered(self) -> None:
        self._failures, self._opened_at = 0, None

    def failed(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self.open()

    def open(self) -> None:
        self._opened_at = self._clock()
