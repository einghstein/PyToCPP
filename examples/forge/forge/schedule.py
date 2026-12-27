"""Tasks that repeat: `every = 15m`."""
from __future__ import annotations

import sched
from typing import Callable, Iterable

from .clock import Clock
from .model import Task


class Timetable:
    """Calls `work` for each task whenever it is due, for some minutes."""

    def __init__(self, clock: Clock, work: Callable[[Task], bool]) -> None:
        self.clock = clock
        self.work = work
        self.log: list[tuple[str, str, bool]] = []
        self._scheduler = sched.scheduler(clock.minutes, clock.sleep)
        self._end = 0.0
        self._errors: dict[str, int] = {}

    def _due(self, task: Task, priority: int, *, planned: float) -> None:
        worked = self.work(task)
        self.log.append((f"{self.clock.now():%H:%M}", task.name, worked))
        self._errors[task.name] = 0 if worked else self._errors.get(task.name, 0) + 1
        pause = task.every * 2 ** min(self._errors[task.name], 4)      # a task that fails gets more rest
        if planned + pause <= self._end:
            self._scheduler.enterabs(planned + pause, priority, self._due, (task, priority), {"planned": planned + pause})

    def run(self, tasks: Iterable[Task], minutes: int) -> list[tuple[str, str, bool]]:
        start = self.clock.minutes()
        self._end = start + minutes
        for priority, task in enumerate(tasks):
            self._scheduler.enterabs(start, priority, self._due, argument=(task, priority), kwargs={"planned": start})
        self._scheduler.run()
        return self.log
