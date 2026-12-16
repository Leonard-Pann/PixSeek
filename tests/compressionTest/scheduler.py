"""Bounded parallel dispatch; native subprocesses perform the CPU-heavy work."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import Event
from typing import Callable, Iterable, Iterator, TypeVar

from engine import BenchmarkCancelled

Job = TypeVar("Job")
Result = TypeVar("Result")


def run_jobs(jobs: Iterable[Job], workers: int, task: Callable[[Job], Result],
             stop_event: Event) -> Iterator[tuple[Job, Result]]:
    if workers < 1:
        raise ValueError("workers must be positive")
    if workers == 1:
        try:
            for job in jobs:
                if stop_event.is_set():
                    raise BenchmarkCancelled()
                yield job, task(job)
        finally:
            stop_event.set()
        return

    executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="photo")
    pending = {}
    queue = iter(jobs)

    def submit_next():
        if stop_event.is_set():
            raise BenchmarkCancelled()
        try:
            job = next(queue)
        except StopIteration:
            return
        pending[executor.submit(task, job)] = job

    try:
        for _ in range(workers):
            submit_next()
        while pending:
            if stop_event.is_set():
                raise BenchmarkCancelled()
            done, _ = wait(pending, timeout=.1, return_when=FIRST_COMPLETED)
            for future in done:
                job = pending.pop(future)
                yield job, future.result()
                submit_next()
    finally:
        stop_event.set()
        for future in pending:
            future.cancel()
        executor.shutdown(wait=True, cancel_futures=True)
