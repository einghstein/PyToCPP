from abc import ABC, abstractmethod
import math

class Shape(ABC):
    @property
    @abstractmethod
    def area(self): ...
    @abstractmethod
    def name(self): ...
    def __lt__(self, o): return self.area < o.area
    def __str__(self): return "%s %.2f" % (self.name(), self.area)

class Circle(Shape):
    def __init__(self, r): self._r = r
    @property
    def radius(self): return self._r
    @radius.setter
    def radius(self, v):
        if v < 0: raise ValueError("negative")
        self._r = v
    @property
    def area(self): return math.pi * self._r ** 2
    def name(self): return "circle"

class Rect(Shape):
    def __init__(self, w, h): self.w, self.h = w, h
    @property
    def area(self): return self.w * self.h
    def name(self): return "rect"
    @classmethod
    def square(cls, s): return cls(s, s)
    @staticmethod
    def valid(w): return w > 0

class Square(Rect):
    def __init__(self, s): super().__init__(s, s)
    def name(self): return "square"
    @classmethod
    def square(cls, s): return cls(s)

shapes = [Circle(1), Rect(2, 3), Square(2), Rect.square(1.5), Square.square(3)]
for s in sorted(shapes): print(s)
print(sum(s.area for s in shapes if isinstance(s, Rect)))
c = shapes[0]
c.radius = 2
print(c.radius, round(c.area, 3))
try: c.radius = -1
except ValueError as e: print("err", e)
try: Shape()
except TypeError as e: print("abstract")
print(Rect.valid(0), shapes[1].valid(3))

class Vec:
    def __init__(self, *c): self.c = list(c)
    def __add__(self, o): return Vec(*[a+b for a,b in zip(self.c, o.c)])
    def __sub__(self, o): return Vec(*[a-b for a,b in zip(self.c, o.c)])
    def __mul__(self, k):
        if isinstance(k, Vec): return sum(a*b for a,b in zip(self.c,k.c))
        return Vec(*[a*k for a in self.c])
    __rmul__ = __mul__
    def __neg__(self): return self * -1
    def __abs__(self): return math.sqrt(self*self)
    def __len__(self): return len(self.c)
    def __getitem__(self, i): return self.c[i]
    def __setitem__(self, i, v): self.c[i] = v
    def __iter__(self): return iter(self.c)
    def __contains__(self, x): return x in self.c
    def __bool__(self): return any(self.c)
    def __repr__(self): return f"Vec{tuple(self.c)}"
    def __hash__(self): return hash(tuple(self.c))
    def __eq__(self, o): return isinstance(o, Vec) and self.c == o.c

a, b = Vec(1,2,3), Vec(4,5,6)
print(a+b, b-a, a*b, a*2, 3*a, -a, abs(a))
a[0] += 10
print(a, len(a), a[-1], list(a), 3 in a, bool(Vec(0,0)), max(a), sorted(b, reverse=True))
x, y, z = a
print(x+y+z, {a, b, Vec(4,5,6)} == {b, a}, len({a, b, Vec(4,5,6)}))
print(sum([a, b], Vec(0,0,0)))
