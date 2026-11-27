import threading
from concurrent.futures import ThreadPoolExecutor

from openleadscore.enrich.fit.fetch.once import OnceCache


def test_each_key_is_computed_once_even_when_threads_ask_together() -> None:
    cache: OnceCache[str, int] = OnceCache()
    computed: list[str] = []
    start = threading.Barrier(8)

    def compute(key: str) -> int:
        computed.append(key)
        return len(computed)

    def ask(key: str) -> int:
        start.wait()
        return cache.get(key, lambda: compute(key))

    with ThreadPoolExecutor(8) as pool:
        values = list(pool.map(ask, ["a"] * 4 + ["b"] * 4))
    assert sorted(computed) == ["a", "b"]
    assert len(set(values[:4])) == 1 and len(set(values[4:])) == 1
    assert cache.get("a", lambda: 99) == values[0]
