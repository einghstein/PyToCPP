"""Small things that installed packages do and that used to fail."""
import re
from abc import ABC, abstractmethod
from typing import NamedTuple, NewType, cast

Name = NewType("Name", str)


class Flag(NamedTuple):
    on: bool
    label: str

    def __bool__(self):
        return self.on


class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...


class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side = side

    def area(self, scale: float = 1.0) -> float:
        return self.side * self.side * scale


class Dot(Shape):
    def area(self) -> float:
        return 0.0


def pick(options, name, default=None):
    value = options.get(name, default)
    if value is None:
        return "nothing"
    return value.lower()


def clean(text: str) -> Name:
    return Name(text.strip())


print([bool(f) for f in (Flag(True, "a"), Flag(False, "b"))], len(Flag(False, "c")), Flag(False, "d"))
shapes: list[Shape] = [Square(3), Dot()]
print([s.area() for s in shapes], Square(2).area(scale=2.5))
print(pick({"a": "YES"}, "a"), pick({"a": "YES"}, "b"))
print(clean("  x "), cast(str, clean(" y ")).upper(), type(clean("z")).__name__)
print(re.findall(r"\w+", "žluťoučký kůň", re.UNICODE), re.sub("K", "-", "kůň", flags=re.I | re.U))
