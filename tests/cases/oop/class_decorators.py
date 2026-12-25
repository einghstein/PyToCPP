"""Class decorators that give the class back."""
from dataclasses import dataclass
from typing import Callable

HANDLERS: dict[str, type["Handler"]] = {}
order: list[str] = []


class Handler:
    prefix = "?"

    def __init__(self, name: str) -> None:
        self.name = name

    def handle(self, text: str) -> str:
        return f"{self.prefix}{self.name}:{text}"


def handles(*kinds: str) -> Callable[[type[Handler]], type[Handler]]:
    print("decorating for", kinds)

    def add(cls: type[Handler]) -> type[Handler]:
        for kind in kinds:
            HANDLERS[kind] = cls
        order.append(cls.__name__)
        return cls
    return add


def noted(cls):
    order.append("noted " + cls.__name__)
    return cls


@handles("a", "b")
class First(Handler):
    prefix = "1"


@noted
@handles("c")
class Second(First):
    def handle(self, text: str) -> str:
        return super().handle(text).upper()


@noted
@dataclass
class Point:
    x: int
    y: int = 2


def local() -> str:
    @noted
    class Inner:
        value = 5
    return f"{Inner().value} {Inner.__name__}"


for kind, cls in HANDLERS.items():
    print(kind, cls.__name__, cls.prefix, cls("n").handle("text"))
print(order, Point(1), Point(1) == Point(1, 2))
print(local(), local(), order)
print(isinstance(HANDLERS["c"]("z"), First), HANDLERS["a"] is First)
