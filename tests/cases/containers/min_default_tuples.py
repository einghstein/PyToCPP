"""min() and max() with default=, where the result can be a tuple, an object or None."""
from __future__ import annotations

from typing import Optional


def best(pairs: list[tuple[float, int]]) -> Optional[tuple[float, int]]:
    return min(pairs, default=None)


def longest(words: list[str]) -> str | None:
    return max(words, key=len, default=None)


def lowest(points: dict[str, tuple[int, int]]) -> tuple[str, int] | None:
    pairs = [(name, p[1]) for name, p in points.items()]
    return min(pairs, key=lambda pair: (pair[1], pair[0]), default=None)


def mixed(rows: list, flag: bool):
    fits = [(score, i) for i, row in enumerate(rows) if (score := row.get("score")) is not None]
    return max(fits, default=None) if flag else min(fits, key=lambda f: f[1], default=("none", -1))


for pairs in ([], [(2.5, 1), (2.5, 0), (3.0, 9)]):
    found = best(pairs)
    print(found, "nothing" if found is None else found[1] + 1)
print(longest([]), longest(["a", "ccc", "bbb"]))
print(lowest({}), lowest({"q": (1, 5), "b": (2, 3), "a": (9, 3)}))
rows = [{"score": 3}, {}, {"score": 7.5}, {"score": 1}]
print(mixed(rows, True), mixed(rows, False), mixed([], True), mixed([], False))
print(min([], default=0), max([1, 5], default=0), min({}, default="x"), max((x * 0.5 for x in range(4)), default=None))
