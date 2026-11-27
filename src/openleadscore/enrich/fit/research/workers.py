"""Run one task per item on a pool of worker threads, as the original system's `run_parallel`.

At most `workers` tasks run at once. Results are handed to `on_done` in the main thread in the
order the tasks finish; it returns True to stop starting new tasks. New tasks also stop once the
`deadline` has passed (checked before each start). Tasks already running always finish.

On an interrupt (Ctrl-C, SystemExit) no new task starts, the tasks already running finish and are
handed to `on_done`, then the interrupt is raised again. The original did not wait for them itself
but its process did before exiting, so their results were stored; waiting here keeps the shared
store open until they are.
"""

from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Scheduled[T]:
    not_started: tuple[T, ...]
    timed_out: bool


def run_parallel[T, R](
    items: Sequence[T],
    task: Callable[[T], R],
    on_done: Callable[[T, Future[R]], bool],
    *,
    workers: int,
    deadline: float,
    clock: Callable[[], float],
) -> Scheduled[T]:
    queue = list(reversed(items))
    running: dict[Future[R], T] = {}
    stopped = timed_out = False
    pool = ThreadPoolExecutor(workers, thread_name_prefix="research")
    try:
        while True:
            while queue and len(running) < workers and not stopped:
                if clock() >= deadline:
                    stopped = timed_out = True
                    break
                item = queue.pop()
                running[pool.submit(task, item)] = item
            if not running:
                break
            finished, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                stopped = on_done(running.pop(future), future) or stopped
    except BaseException:
        pool.shutdown(wait=True)  # never more tasks submitted than workers: none is queued
        for future, item in running.items():
            on_done(item, future)
        raise
    pool.shutdown()
    return Scheduled(tuple(reversed(queue)), timed_out)
