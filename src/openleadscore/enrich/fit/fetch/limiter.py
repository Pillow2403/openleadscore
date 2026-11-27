"""At most one request per interval to each host, shared safely between threads."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

MIN_INTERVAL_SECONDS = 1.0


@dataclass
class HostLimiter:
    """Reserves request slots per host. `clock` is monotonic seconds (injectable for tests)."""

    interval: float = MIN_INTERVAL_SECONDS
    clock: Callable[[], float] = time.monotonic
    _last_hit: dict[str, float] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def reserve(self, host: str) -> float:
        """Take the next slot of `host`; returns the seconds to wait before sending."""
        with self._lock:
            now = self.clock()
            wait = max(self._last_hit.get(host, 0) + self.interval - now, 0)
            self._last_hit[host] = now + wait
        return wait
