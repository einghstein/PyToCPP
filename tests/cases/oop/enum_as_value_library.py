"""Enum classes given to builtins, as keys, and kept in variables."""
from enum import Enum
from collections import defaultdict
from typing import Callable


class Color(Enum):
    RED = 1
    BLUE = 2


def apply(f: Callable[[int], Color], n: int) -> Color:
    return f(n)


print(list(map(Color, [1, 2])))
print(apply(Color, 2))
xs = ["1", "2"]
print([c.name for c in map(Color, map(int, xs))])
print(sorted(Color, key=lambda c: -c.value), sum(c.value for c in Color), max(Color, key=lambda c: c.value))
table = {Color: [1], int: [2]}
print(Color in table, str in table, table[Color])
print({c: i for i, c in enumerate(Color)}, dict(zip(Color, "ab")), set(Color) == {Color.RED, Color.BLUE}, *Color)
kind = Color
print(kind, kind.RED, kind(1), [c for c in kind], isinstance(Color.RED, Color))
if Color:
    print("true", len(Color), Color.__name__)
