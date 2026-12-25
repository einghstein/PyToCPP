"""Compares policies: many runs with different seeds, on several threads."""
from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from statistics import fmean, median
from typing import Callable, Iterable

from .policies import POLICIES, Weighted
from .scenario import Scenario
from .simulation import Port, Result
from .stats import confidence


@dataclass(frozen=True, order=True)
class Job:
    policy: str
    seed: int


class Progress:
    """Counts finished runs from several threads."""

    def __init__(self, total: int, tell: Callable[[int, int], None] | None = None) -> None:
        self.total = total
        self.done = 0
        self._lock = threading.Lock()
        self._tell = tell

    def __call__(self, future: Future[Result]) -> None:
        with self._lock:
            self.done += 1
            if self._tell is not None:
                self._tell(self.done, self.total)


@dataclass
class Comparison:
    policy: str
    waits: list[float]
    incomes: list[float]
    late: float

    @property
    def wait(self) -> tuple[float, float]:
        return confidence(self.waits)


def simulate(scenario: Scenario, job: Job) -> Result:
    return Port(scenario, seed=job.seed, policy=job.policy).run()


def compare(scenario: Scenario, policies: Iterable[str], runs: int, workers: int = 4,
            tell: Callable[[int, int], None] | None = None) -> list[Comparison]:
    jobs = [Job(policy, scenario.seed + i) for policy in policies for i in range(runs)]
    progress = Progress(len(jobs), tell)
    results: dict[Job, Result] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(simulate, scenario, job): job for job in jobs}
        for future in futures:
            future.add_done_callback(progress)
        for future in as_completed(futures):
            results[futures[future]] = future.result()
    assert progress.done == len(jobs)
    table = []
    for policy in dict.fromkeys(job.policy for job in jobs):
        mine = [results[job] for job in sorted(results) if job.policy == policy]
        ships = sum(len(r.ships) for r in mine)
        table.append(Comparison(policy, [r.waiting.mean for r in mine], [r.income.cents / 100 for r in mine],
                                sum(len(r.late) for r in mine) / max(1, ships)))
    return sorted(table, key=lambda c: (fmean(c.waits), c.policy))


def tune(scenario: Scenario, runs: int, low: float = 0.0, high: float = 2.0, rounds: int = 5) -> tuple[float, float]:
    """Golden-section search for the patience of the weighted policy."""
    ratio = (5 ** 0.5 - 1) / 2
    known: dict[float, float] = {}

    def wait(patience: float) -> float:
        patience = round(patience, 6)
        if patience not in known:
            POLICIES["trial"] = Weighted(patience)
            try:
                known[patience] = median(
                    simulate(scenario, Job("trial", scenario.seed + i)).waiting.mean for i in range(runs))
            finally:
                del POLICIES["trial"]
        return known[patience]

    a, b = high - ratio * (high - low), low + ratio * (high - low)
    for _ in range(rounds):
        if wait(a) <= wait(b):
            high, b = b, a
            a = high - ratio * (high - low)
        else:
            low, a = a, b
            b = low + ratio * (high - low)
    best = min(known, key=lambda k: (known[k], k))
    return best, known[best]
