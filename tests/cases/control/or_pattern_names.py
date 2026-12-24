from dataclasses import dataclass
from typing import NamedTuple
@dataclass
class Circle: r: float
@dataclass
class Square: side: float; tag: str = "sq"
@dataclass
class Tri: a: int; b: int
class Deep(Circle): pass
class Out:
    class NT(NamedTuple):
        x: int = 1
    @dataclass
    class DC:
        y: int = 2
def size(s):
    match s:
        case Circle(r=x) | Square(side=x) if x > 100: return "huge"
        case Circle(x) | Square(x): return x
        case Tri(a, b) | Tri(b=b, a=a): return a * b
        case (0, y) | (y, 0) | [_, _, y]: return f"axis {y}"
        case {"w": w, "h": h} | {"width": w, "height": h}: return w * h
        case str(t) | [str(t)]: return "text " + t
        case ("go" | "walk", ("n" | "s") as d) | ("run", d): return "dir " + str(d)
        case int(n) | float(n): return n + 1
        case [first, *rest] | (first, rest): return first, rest
    return None
for s in [Circle(2.0), Square(3.0), Circle(200), Deep(1), Tri(2, 3), (0, 5), (7, 0), [1, 2, 3], {"w": 2, "h": 3}, {"width": 4, "height": 5, "z": 1}, "abc", ["q"], ("go", "n"), ("walk", "x"), ("run", "far"), 5, 2.5, [9, 8, 7, 6], [], None]:
    print(repr(s), "->", size(s))
def cmd(line: str) -> str:
    match line.split():
        case ["go", d] | ["walk", "to", d] | [d] if len(d) > 1: return f"going {d}"
        case ["take", *things] | ["get", *things]: return f"take {things}"
        case _: return "?"
print([cmd(x) for x in ("go north", "walk to east", "west", "n", "take a b", "get", "go x")])
print(Out.NT(), Out.DC(), Deep(1), Deep(1) == Circle(1), Deep(1) == Deep(1))
