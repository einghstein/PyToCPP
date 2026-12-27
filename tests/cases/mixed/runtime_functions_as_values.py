"""Functions of the standard library stored in variables, parameters and fields."""
from __future__ import annotations

import math
import os
import random
import time
from typing import Any, Callable


def measure(work: Callable[[], Any], clock: Callable[[], float] = time.perf_counter) -> bool:
    start = clock()
    work()
    return clock() - start >= 0


class Ticker:
    def __init__(self, now: Callable[[], Any] = time.monotonic, pause: Callable[[float], None] = time.sleep) -> None:
        self.now = now
        self.pause = pause

    def tick(self) -> Any:
        self.pause(0)
        return self.now()


class Fixed:
    def __init__(self) -> None:
        self.at = 0

    def now(self) -> int:
        self.at += 1
        return self.at

    def pause(self, seconds: float) -> None:
        self.at += 10


print(measure(lambda: sum(range(10))), measure(time.time, time.monotonic))
fixed = Fixed()
print(Ticker().tick() > 0, Ticker(fixed.now, fixed.pause).tick(), Ticker(fixed.now).tick())
roll = random.random
print(0 <= roll() < 1, [f(2.25) for f in (math.sqrt, math.floor)])
table: dict[str, Callable[[], Any]] = {"pid": os.getpid, "cwd": os.getcwd}
print(table["pid"]() == os.getpid(), table["cwd"]() == os.getcwd())
clocks = [time.time, time.perf_counter, time.process_time]
print(all(c() >= 0 for c in clocks))
