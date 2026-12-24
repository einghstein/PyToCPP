import functools
from functools import singledispatch
from dataclasses import dataclass

@dataclass
class Shape: name: str = "?"
@dataclass
class Circle(Shape): r: float = 1.0
@dataclass
class Ring(Circle): hole: float = 0.5
class Other(Shape): pass

@singledispatch
def show(x, depth=0, *, mark="-"):
    """Shows anything."""
    return f"{mark}{'  ' * depth}{type(x).__name__}?"

@show.register
def _(x: int, depth=0, *, mark="-"): return f"{mark}int {x + depth}"
@show.register
def _(x: bool, depth=0, *, mark="-"): return f"{mark}bool {x}"
@show.register(str)
def show_text(x, depth=0, *, mark="-"): return f"{mark}str {x.upper()}"
@show.register(list)
@show.register(tuple)
def _(x, depth=0, *, mark="-"): return f"{mark}[" + ", ".join(show(i, depth + 1, mark="") for i in x) + "]"
@show.register
def _(x: Shape, depth=0, *, mark="-"): return f"{mark}shape {x.name}"
@show.register
def _(x: Circle, depth=0, *, mark="-"): return f"{mark}circle {x.r}"
@show.register
def _(x: None, depth=0, *, mark="-"): return f"{mark}nothing"
@show.register
def _(x: dict | set, depth=0, *, mark="-"): return f"{mark}{len(x)} things"

for v in [3, True, "abc", [1, "z", [False, None]], (2,), Shape("s"), Circle(r=2.0), Ring(), Other(), None, {1: 2}, {1, 2}, 2.5, b"x"]:
    print(show(v), show(v, 1, mark="*"))
print(show_text("direct"), show.__name__)

@functools.singledispatch
def area(s) -> float: raise NotImplementedError(type(s).__name__)
@area.register
def _(s: "Circle") -> float: return round(3.14159 * s.r ** 2, 3)
@area.register
def _(s: Ring) -> float: return round(3.14159 * (s.r ** 2 - s.hole ** 2), 3)
print(area(Circle(r=3)), area(Ring()), sum(map(area, [Circle(), Ring()])))
try: area(Shape())
except NotImplementedError as e: print("no area for", e)
