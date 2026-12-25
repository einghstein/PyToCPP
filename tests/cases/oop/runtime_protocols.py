"""isinstance() with a protocol of the program."""
import sys
from datetime import date, datetime
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Reports(Protocol):
    def report(self) -> str: ...


@runtime_checkable
class Sized2(Protocol):
    width: int
    height: int

    def area(self) -> int: ...


class Plugin:
    name = "plain"

    def run(self) -> str:
        return self.name


class Loud(Plugin):
    name = "loud"

    def report(self) -> str:
        return "LOUD"


class Box(Plugin):
    name = "box"

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height

    def area(self) -> int:
        return self.width * self.height

    def report(self) -> str:
        return f"{self.width}x{self.height}"


class Half:
    width = 3
    height = 4


plugins: list[Plugin] = [Plugin(), Loud(), Box(2, 3)]
for p in plugins:
    if isinstance(p, Reports):
        print(p.name, p.report())
    else:
        print(p.name, "has nothing to report")
    if isinstance(p, Sized2) and p.width > 1:
        print(p.area(), p.height)
print([isinstance(p, Sized2) for p in plugins], isinstance(Half(), Sized2), isinstance(3, Reports))
things: list[Any] = [None, "x", Loud(), Box(1, 1), Half()]
print([type(t).__name__ for t in things if isinstance(t, Reports)], [isinstance(t, (Sized2, str)) for t in things])
print([p.report() for p in plugins if isinstance(p, Reports)])


def scalar(text: Any) -> Any:
    for convert in (int, float, date.fromisoformat, datetime.fromisoformat):
        try:
            return convert(text)
        except ValueError:
            continue
    return text


print([scalar(t) for t in ("1", "2.5", "2024-01-02", "2024-01-02T03:04", "zz")])
args: list[Any] = [1, 5]
print(list(range(*args)), list(range(*(2, 9, 3))))
