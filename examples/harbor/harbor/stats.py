"""Statistics that are collected while the simulation runs."""
from __future__ import annotations

import bisect
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Protocol, Sequence


class Collector(Protocol):
    name: str

    def summary(self) -> dict[str, float]: ...


class Tally:
    """Mean and variance without keeping the values (Welford)."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.count = 0
        self.mean = 0.0
        self._squares = 0.0
        self.low = math.inf
        self.high = -math.inf

    def add(self, value: float) -> None:
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        self._squares += delta * (value - self.mean)
        self.low = min(self.low, value)
        self.high = max(self.high, value)

    def __iadd__(self, value: float) -> Tally:
        self.add(value)
        return self

    @property
    def variance(self) -> float:
        return self._squares / (self.count - 1) if self.count > 1 else 0.0

    @property
    def deviation(self) -> float:
        return math.sqrt(self.variance)

    def merge(self, other: Tally) -> Tally:
        both = Tally(self.name)
        both.count = self.count + other.count
        if both.count:
            delta = other.mean - self.mean
            both.mean = self.mean + delta * other.count / both.count
            both._squares = self._squares + other._squares + delta ** 2 * self.count * other.count / both.count
        both.low, both.high = min(self.low, other.low), max(self.high, other.high)
        return both

    def summary(self) -> dict[str, float]:
        if not self.count:
            return {"count": 0}
        return {"count": self.count, "mean": self.mean, "dev": self.deviation, "min": self.low, "max": self.high}


class Samples(Tally):
    """Keeps the values as well, sorted, for medians and percentiles."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._sorted: list[float] = []

    def add(self, value: float) -> None:
        super().add(value)
        bisect.insort(self._sorted, value)

    def percentile(self, share: float) -> float:
        if not self._sorted:
            raise ValueError(f"{self.name}: no values")
        place = share * (len(self._sorted) - 1)
        below = math.floor(place)
        above = min(below + 1, len(self._sorted) - 1)
        part = place - below
        return self._sorted[below] * (1 - part) + self._sorted[above] * part

    def histogram(self, bins: int) -> Iterator[tuple[float, float, int]]:
        if not self._sorted:
            return
        width = (self.high - self.low) / bins or 1.0
        counts = Counter(min(int((v - self.low) / width), bins - 1) for v in self._sorted)
        for i in range(bins):
            yield self.low + i * width, self.low + (i + 1) * width, counts[i]

    def summary(self) -> dict[str, float]:
        out = super().summary()
        if self._sorted:
            out |= {"p50": self.percentile(0.5), "p95": self.percentile(0.95)}
        return out


@dataclass
class Level:
    """The average of something that changes over time, like the length of a queue."""

    name: str
    value: float = 0.0
    since: float = 0.0
    area: float = 0.0
    peak: float = 0.0
    history: list[tuple[float, float]] = field(default_factory=list, repr=False)

    def set(self, value: float, now: float) -> None:
        self.area += self.value * (now - self.since)
        self.value, self.since = value, now
        self.peak = max(self.peak, value)
        if self.history and self.history[-1][0] == now:
            self.history[-1] = (now, value)
        else:
            self.history.append((now, value))

    def change(self, by: float, now: float) -> None:
        self.set(self.value + by, now)

    def average(self, now: float) -> float:
        return (self.area + self.value * (now - self.since)) / now if now else self.value

    def at(self, time: float) -> float:
        place = bisect.bisect_right(self.history, (time, math.inf)) - 1
        return self.history[place][1] if place >= 0 else 0.0

    def summary(self) -> dict[str, float]:
        return {"mean": self.average(self.since), "max": self.peak}


# Two-sided 95 % points of the t distribution.
_T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228)


def confidence(values: Sequence[float]) -> tuple[float, float]:
    """Mean and half the width of its 95 % interval."""
    tally = Tally("runs")
    for v in values:
        tally += v
    if tally.count < 2:
        return tally.mean, math.nan
    factor = _T95[tally.count - 2] if tally.count - 2 < len(_T95) else 1.96
    return tally.mean, factor * tally.deviation / math.sqrt(tally.count)


def describe(collectors: Iterable[Collector]) -> dict[str, dict[str, float]]:
    return {c.name: {k: round(v, 3) for k, v in c.summary().items()} for c in collectors}
