"""type(x).__name__ of values whose class is not known, and classes as values."""
from enum import Enum


class Color(Enum):
    RED = 1

    def __str__(self):
        return "red"


class A:
    pass


def show(x) -> str:
    return type(x).__name__


things = [1, "a", 2.5, None, True, [1], (1, 2), {"a": 1}, {1}, Color.RED, A(), int, Color, b"x", range(3)]
print([show(x) for x in things])
makers = [int, str, Color, A, list, len, show]
for m in makers:
    print(getattr(m, "__name__", "?"), end=" ")
print()
for m in [Color, int]:
    try:
        print(m(1))
    except ValueError as e:
        print(e)
print(getattr([1], "__name__", "none"), hasattr([1], "__name__"))
