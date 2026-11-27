import threading
import time
from collections.abc import Callable
from concurrent.futures import Future

import pytest

from openleadscore.enrich.fit.research.workers import run_parallel

FAR = float("inf")


def collector() -> tuple[list[int], Callable[[int, Future[int]], bool]]:
    done: list[int] = []

    def on_done(item: int, future: Future[int]) -> bool:
        done.append(future.result())
        return False

    return done, on_done


def test_every_item_runs_with_at_most_workers_at_once() -> None:
    lock, active, peak = threading.Lock(), [0], [0]

    def task(item: int) -> int:
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.002)
        with lock:
            active[0] -= 1
        return item * 10

    done, on_done = collector()
    scheduled = run_parallel(
        range(40),
        task,
        on_done,
        workers=4,
        deadline=FAR,
        clock=time.monotonic,
    )
    assert sorted(done) == [n * 10 for n in range(40)] and peak[0] <= 4
    assert scheduled.not_started == () and not scheduled.timed_out


def test_results_come_in_the_order_tasks_finish() -> None:
    release = {n: threading.Event() for n in range(3)}

    def task(item: int) -> int:
        release[item].wait(5)
        return item

    order: list[int] = []

    def on_done(item: int, future: Future[int]) -> bool:
        order.append(future.result())
        if order == [2]:
            release[0].set()
        elif order == [2, 0]:
            release[1].set()
        return False

    release[2].set()
    run_parallel([0, 1, 2], task, on_done, workers=3, deadline=FAR, clock=time.monotonic)
    assert order == [2, 0, 1]


def test_no_new_item_starts_after_the_deadline() -> None:
    ticks = iter([0.0, 1.0, 2.0, 3.0, 4.0])
    done, on_done = collector()
    scheduled = run_parallel(
        [1, 2, 3, 4, 5],
        lambda n: n,
        on_done,
        workers=1,
        deadline=2.0,
        clock=lambda: next(ticks),
    )
    assert done == [1, 2] and scheduled.not_started == (3, 4, 5) and scheduled.timed_out


def test_on_done_can_stop_new_items_while_running_ones_finish() -> None:
    started: list[int] = []
    gate = threading.Event()

    def task(item: int) -> int:
        started.append(item)
        if item == 1:
            gate.wait(5)
        return item

    finished: list[int] = []

    def on_done(item: int, future: Future[int]) -> bool:
        finished.append(future.result())
        gate.set()
        return item == 2

    scheduled = run_parallel(
        [1, 2, 3, 4], task, on_done, workers=2, deadline=FAR, clock=time.monotonic
    )
    assert sorted(started) == [1, 2] and finished == [2, 1]
    assert scheduled.not_started == (3, 4) and not scheduled.timed_out


def test_an_interrupt_lets_running_items_finish_then_is_raised_again() -> None:
    gate = threading.Event()

    def task(item: int) -> int:
        if item == 1:
            gate.wait(5)
        return item

    finished: list[int] = []

    def on_done(item: int, future: Future[int]) -> bool:
        finished.append(future.result())
        if item == 2:
            gate.set()
            raise KeyboardInterrupt
        return False

    with pytest.raises(KeyboardInterrupt):
        run_parallel([1, 2, 3, 4], task, on_done, workers=2, deadline=FAR, clock=time.monotonic)
    assert finished == [2, 1]
