"""timeit: how long a function takes.  Code in strings cannot be run by a translated program."""
from __future__ import annotations

import time
from typing import Any, Callable, Optional

default_timer = time.perf_counter
default_number = 1000000
default_repeat = 5


class Timer:
    def __init__(self, stmt: Any, setup: Any = None, timer: Callable[[], float] = time.perf_counter) -> None:
        for given in (stmt, setup):
            if isinstance(given, str):
                raise NotImplementedError("timeit: give a function, not code in a string")
        self._stmt = stmt
        self._setup = setup
        self._timer = timer

    def timeit(self, number: int = 1000000) -> float:
        if self._setup is not None:
            self._setup()
        start = self._timer()
        for _ in range(number):
            self._stmt()
        return self._timer() - start

    def repeat(self, repeat: int = 5, number: int = 1000000) -> list[float]:
        return [self.timeit(number) for _ in range(repeat)]

    def autorange(self, callback: Optional[Callable[[int, float], Any]] = None) -> tuple[int, float]:
        i = 1
        while True:
            for j in (1, 2, 5):
                number = i * j
                taken = self.timeit(number)
                if callback:
                    callback(number, taken)
                if taken >= 0.2:
                    return number, taken
            i *= 10


def timeit(stmt: Any, setup: Any = None, timer: Callable[[], float] = time.perf_counter, number: int = 1000000) -> float:
    return Timer(stmt, setup, timer).timeit(number)


def repeat(stmt: Any, setup: Any = None, timer: Callable[[], float] = time.perf_counter, repeat: int = 5,
           number: int = 1000000) -> list[float]:
    return Timer(stmt, setup, timer).repeat(repeat, number)
