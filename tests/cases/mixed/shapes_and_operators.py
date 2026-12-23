from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from functools import total_ordering, cached_property
import math

class Kind(Enum):
    CIRCLE = auto()
    RECT = auto()

class Shape(ABC):
    count = 0
    def __init__(self, name: str):
        self.name = name
        Shape.count += 1
    @property
    @abstractmethod
    def area(self) -> float: ...
    def __lt__(self, other: Shape) -> bool:
        return self.area < other.area
    def __repr__(self):
        return f"{type(self).__name__}({self.name!r}, {self.area:.2f})"

class Circle(Shape):
    kind = Kind.CIRCLE
    def __init__(self, r: float):
        super().__init__("circle")
        self.r = r
    @property
    def area(self):
        return math.pi * self.r ** 2

class Rect(Shape):
    kind = Kind.RECT
    def __init__(self, w: float, h: float):
        super().__init__("rect")
        self.w, self.h = w, h
    @property
    def area(self):
        return self.w * self.h

@total_ordering
@dataclass
class Version:
    major: int
    minor: int = 0
    tags: list[str] = field(default_factory=list)
    def __lt__(self, other):
        return (self.major, self.minor) < (other.major, other.minor)
    @cached_property
    def label(self):
        print("computing")
        return f"v{self.major}.{self.minor}"

shapes = [Circle(1.5), Rect(2.0, 3.0), Rect(1.0, 1.0)]
print(sorted(shapes), Shape.count, max(shapes))
print([s.kind.name for s in shapes], shapes[0].kind is Kind.CIRCLE)
v = Version(1, 2)
v.tags.append("beta")
print(v, v.label, v.label, Version(2) > v, Version(1, 2) == Version(1, 2), v >= Version(1, 1))

class Matrix:
    def __init__(self, rows):
        self.rows = rows
    def __matmul__(self, o):
        return Matrix([[sum(a * b for a, b in zip(r, c)) for c in zip(*o.rows)] for r in self.rows])
    def __mul__(self, k):
        return Matrix([[x * k for x in r] for r in self.rows])
    __rmul__ = __mul__
    def __eq__(self, o):
        return isinstance(o, Matrix) and self.rows == o.rows
    def __getitem__(self, ij):
        i, j = ij
        return self.rows[i][j]
    def __str__(self):
        return "\n".join(" ".join(f"{x:3}" for x in r) for r in self.rows)

m = Matrix([[1, 2], [3, 4]])
print(m @ m)
print(2 * m, (m * 2)[1, 0], m == Matrix([[1, 2], [3, 4]]), m == 5)

class Mixin:
    def describe(self):
        return "I am " + self.title()
class Named:
    def __init__(self, n):
        self.n = n
    def title(self):
        return self.n.title()
class Both(Mixin, Named):
    pass
print(Both("bob").describe())
