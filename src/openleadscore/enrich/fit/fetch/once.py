"""A cache that computes each key once, safe for threads (shared by parallel fetchers)."""

import threading
from collections.abc import Callable


class OnceCache[K, V]:
    """`get(key, compute)` runs `compute` at most once per key; other threads asking for the same
    key meanwhile wait for that result instead of computing it again."""

    def __init__(self) -> None:
        self._values: dict[K, V] = {}
        self._key_locks: dict[K, threading.Lock] = {}
        self._lock = threading.Lock()

    def get(self, key: K, compute: Callable[[], V]) -> V:
        with self._lock:
            key_lock = self._key_locks.setdefault(key, threading.Lock())
        with key_lock:  # a key's value is only written under its own lock
            if key not in self._values:
                self._values[key] = compute()
            return self._values[key]
