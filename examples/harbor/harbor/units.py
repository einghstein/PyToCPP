"""Amounts with a unit, so that hours and money cannot be mixed up."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import total_ordering
import re


class UnitError(ValueError):
    pass


@total_ordering
@dataclass(frozen=True)
class Money:
    cents: int

    @classmethod
    def of(cls, amount: float | str) -> Money:
        if isinstance(amount, str):
            found = re.fullmatch(r"\s*(-?)(\d+)(?:\.(\d{1,2}))?\s*(?:EUR|€)?\s*", amount)
            if found is None:
                raise UnitError(f"not an amount of money: {amount!r}")
            sign, whole, part = found.groups()
            cents = int(whole) * 100 + int((part or "0").ljust(2, "0"))
            return cls(-cents if sign else cents)
        return cls(round(amount * 100))

    def __add__(self, other: Money) -> Money:
        return Money(self.cents + other.cents)

    def __radd__(self, other: int) -> Money:
        if other == 0:                      # sum() starts with 0
            return self
        return NotImplemented

    def __sub__(self, other: Money) -> Money:
        return Money(self.cents - other.cents)

    def __mul__(self, factor: float) -> Money:
        return Money(round(self.cents * factor))

    __rmul__ = __mul__

    def __truediv__(self, other: Money | int) -> float | Money:
        if isinstance(other, Money):
            return self.cents / other.cents
        return Money(round(Fraction(self.cents, other)))

    def __neg__(self) -> Money:
        return Money(-self.cents)

    def __bool__(self) -> bool:
        return self.cents != 0

    def __lt__(self, other: Money) -> bool:
        return self.cents < other.cents

    def __str__(self) -> str:
        sign = "-" if self.cents < 0 else ""
        whole, part = divmod(abs(self.cents), 100)
        return f"{sign}{whole:,}.{part:02d} EUR"

    def __format__(self, spec: str) -> str:
        return format(str(self), spec)


_DURATION = re.compile(r"(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>min|m|hours?|h|days?|d)", re.IGNORECASE)
_MINUTES = {"m": 1, "min": 1, "h": 60, "hour": 60, "hours": 60, "d": 1440, "day": 1440, "days": 1440}


def minutes(text: str | int | float) -> float:
    """`"1h 30min"` is 90.0; a plain number is minutes already."""
    if isinstance(text, (int, float)):
        return float(text)
    total, end = 0.0, 0
    for match in _DURATION.finditer(text):
        if text[end:match.start()].strip():
            raise UnitError(f"not a duration: {text!r}")
        total += float(match["number"]) * _MINUTES[match["unit"].lower()]
        end = match.end()
    if end == 0 or text[end:].strip():
        raise UnitError(f"not a duration: {text!r}")
    return total


def clock(time: float) -> str:
    """Minutes since the start as `day 2 07:45`."""
    days, rest = divmod(int(time), 1440)
    return f"day {days + 1} {rest // 60:02d}:{rest % 60:02d}"


def span(length: float) -> str:
    """A length of time for people: `2d 3h`, `45min`."""
    left = round(length)
    parts = []
    for size, unit in ((1440, "d"), (60, "h"), (1, "min")):
        amount, left = divmod(left, size)
        if amount:
            parts.append(f"{amount}{unit}")
    return " ".join(parts[:2]) or "0min"
