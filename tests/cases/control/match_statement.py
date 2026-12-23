from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


def describe(value):
    match value:
        case 0:
            return "zero"
        case -1 | 1:
            return "unit"
        case True:
            return "true"
        case None:
            return "none"
        case int(n) if n > 100:
            return f"big {n}"
        case int():
            return "int"
        case "hello" | "hi":
            return "greeting"
        case str(s):
            return "text of length " + str(len(s))
        case []:
            return "empty"
        case [a]:
            return f"single {a}"
        case [a, b]:
            return f"pair {a} {b}"
        case [first, *rest]:
            return f"first {first}, rest {rest}"
        case {"type": "circle", "r": r}:
            return f"circle {r}"
        case {"type": kind, **extra}:
            return f"shape {kind} {extra}"
        case Point(x=0, y=0):
            return "origin"
        case Point(x=0, y=y):
            return f"on y axis at {y}"
        case Point() as p:
            return f"point {p.x},{p.y}"
        case _:
            return "unknown"


values = [0, 1, -1, 7, 500, None, "hi", "python", [], [1], (2, 3), [1, 2, 3, 4],
          {"type": "circle", "r": 5}, {"type": "square", "side": 2}, Point(0, 0),
          Point(0, 4), Point(2, 3), 2.5]
for v in values:
    print(v, "=>", describe(v))


def command(text):
    match text.split():
        case ["go", ("north" | "south") as d]:
            return "walking " + d
        case ["take", *items] if items:
            return "taking " + ", ".join(items)
        case [_]:
            return "one word"
    return "?"


for c in ["go north", "go up", "take a b c", "take", "look", ""]:
    print(repr(c), command(c))
