"""The time, which tests can set."""
from __future__ import annotations

import datetime as dt
import os
import time
from contextlib import contextmanager
from typing import Iterator, Optional

VARIABLE = "FORGE_NOW"


class Clock:
    """The real time, or a fixed one that only moves when somebody sleeps."""

    def __init__(self, fixed: Optional[str] = None) -> None:
        text = os.environ.get(VARIABLE) if fixed is None else fixed
        self._fixed = dt.datetime.fromisoformat(text) if text else None

    @property
    def is_fixed(self) -> bool:
        return self._fixed is not None

    def now(self) -> dt.datetime:
        return self._fixed or dt.datetime.now().replace(microsecond=0)

    def minutes(self) -> float:
        moment = self.now()
        return moment.toordinal() * 24 * 60 + moment.hour * 60 + moment.minute

    def sleep(self, minutes: float) -> None:
        if self._fixed is not None:
            self._fixed += dt.timedelta(minutes=minutes)
        else:
            time.sleep(minutes * 60)

    @contextmanager
    def stopwatch(self) -> Iterator[list[float]]:
        """A list that holds the seconds once the block is left."""
        result: list[float] = []
        start = time.perf_counter()
        try:
            yield result
        finally:
            result.append(0.0 if self.is_fixed else time.perf_counter() - start)


def parse_duration(text: str) -> float:
    """'90', '90s', '5m' or '1h30m' in seconds."""
    units = {"s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}
    total, digits = 0.0, ""
    for c in text.strip().lower():
        if c.isdigit() or c == ".":
            digits += c
        elif c in units and digits:
            total += float(digits) * units[c]
            digits = ""
        else:
            raise ValueError(f"not a duration: {text!r}")
    if digits:
        total += float(digits)
    elif not total:
        raise ValueError(f"not a duration: {text!r}")
    return total
