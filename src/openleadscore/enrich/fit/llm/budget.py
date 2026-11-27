"""The spending cap of one run. Safe for parallel workers: `reserve` holds the expected cost of a
domain in progress so that other workers cannot spend past the cap meanwhile."""

import threading

from openleadscore.core.errors import StopRunError


class BudgetReachedError(StopRunError):
    """The next paid step would exceed the run's budget: stop cleanly, call no paid API."""


class Budget:
    def __init__(self, limit_usd: float) -> None:
        self.limit_usd = limit_usd
        self.spent_usd = 0.0
        self.reserved_usd = 0.0
        self._lock = threading.Lock()

    def check(self, expected_usd: float) -> None:
        """Raise BudgetReachedError when `expected_usd` more would exceed the limit."""
        with self._lock:
            self._over(expected_usd)

    def reserve(self, expected_usd: float) -> None:
        """Like `check`, then hold `expected_usd` until `release`."""
        with self._lock:
            self._over(expected_usd)
            self.reserved_usd += expected_usd

    def release(self, expected_usd: float) -> None:
        with self._lock:
            self.reserved_usd = max(self.reserved_usd - expected_usd, 0.0)

    def spend(self, usd: float) -> None:
        with self._lock:
            self.spent_usd += usd

    def _over(self, expected_usd: float) -> None:
        if self.spent_usd + self.reserved_usd + expected_usd > self.limit_usd:
            raise BudgetReachedError(
                "budget_reached",
                f"budget {self.limit_usd:.2f} USD reached (spent {self.spent_usd:.4f} USD, "
                f"next domain needs about {expected_usd:.4f} USD)",
            )
