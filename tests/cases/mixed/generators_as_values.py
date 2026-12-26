"""Generators of numbers and strings kept in dynamic values: send, throw, close, return value."""
from __future__ import annotations

from typing import Any


def numbers(n: int):
    total = 0
    try:
        for i in range(n):
            got = yield i
            total += got or 0
    except ValueError as e:
        print("  caught", e)
        yield -1
    finally:
        print("  end of numbers", total)
    return total


def words():
    try:
        while True:
            yield "word"
    finally:
        print("  end of words")


def follow(source: Any):
    result = yield from source
    print("  result", result)
    yield 0.5


def drive(gen: Any, answers: list) -> None:
    out = [next(gen)]
    try:
        for answer in answers:
            out.append(gen.send(answer))
    except StopIteration as stop:
        print("  stop", stop.value)
    print(" ", out, type(gen).__name__)


kept: dict[str, Any] = {"a": numbers(3), "b": words(), "c": numbers(5), "d": numbers(2), "e": 7}
drive(kept["a"], [10, 20, 30])
drive(kept["b"], [None, 1])
kept["b"].close()
print(list(kept["b"]))
print(next(kept["c"]), kept["c"].send(4), kept["c"].throw(ValueError("no")), next(kept["c"], "done"))
drive(follow(kept["d"]), [1, 2, 3])
fresh: Any = numbers(1)
fresh.close()
try:
    fresh.throw(KeyError("k"))
except KeyError as e:
    print("KeyError", e)
for plain in (iter([1, 2]), map(str, [1])):
    thing: Any = plain
    try:
        thing.send(1)
    except AttributeError:
        print("no send", next(thing))


# getattr(): each part is evaluated once, from left to right, the default in any case
class Point:
    x = 1


def told(value: Any) -> Any:
    print("  told", value if isinstance(value, str) else type(value).__name__)
    return value


print(getattr(Point(), "x", told("unused")), getattr(told(Point()), told("x"), told("unused")))
print(getattr(told(Point()), told("x") + "y", [told("used")]), hasattr(told(Point()), told("x") + "y"))
point = Point()
setattr(told(point), told("x"), told("new"))
print(point.x, getattr(point, told("x")))


# A generator stays the same object in every variable, list and dictionary
g = numbers(3)
a: Any = g
b: Any = g
mixed: list[Any] = [1, g, "x", a, numbers(1)]
print(a is b, a == b, a is g, a == g, g == g, a != b, g != mixed[4], mixed[1] is mixed[3], mixed[4] is g)
print(id(a) == id(g), id(b) == id(mixed[1]), hash(a) == hash(g), hash(mixed[3]) == hash(b), id(mixed[4]) == id(g))
owners: dict[Any, str] = {1: "one", "x": "text"}
owners[g] = "first"
owners[a] = "again"
padding = [object() for _ in range(50)]
print(owners[g], owners.get(b), len(owners), g in owners, numbers(1) in owners, mixed.index(a), mixed.count(g), len(padding))
print(len({g, a, b, mixed[1]}), len({mixed[4], g}))


def second(gen):
    return next(gen), gen


value, back = second(mixed[1])
print(value, back is g, next(a), next(b), next(g, "end"), next(back, "end"))
floats = [x / 2 for x in range(3)]
halves = iter(floats)
same: Any = halves
print(same is halves, same == halves, next(same), next(halves), list(same), list(halves))
