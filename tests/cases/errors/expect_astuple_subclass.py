# expect-error: astuple\(\)
from dataclasses import astuple, dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: float


shapes: list[Shape] = [Shape("s"), Circle("c", 2.0)]
print([astuple(s) for s in shapes])
