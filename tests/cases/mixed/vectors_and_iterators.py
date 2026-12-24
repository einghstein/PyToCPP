"""Shapes, visitors, mixins, iterators, context managers, operator overloading."""
from __future__ import annotations
import math, itertools, operator, functools, bisect, heapq, random, time, copy
from abc import ABC, abstractmethod
from contextlib import contextmanager
from typing import ClassVar, Generic, Iterator, Protocol, TypeVar, overload
K = TypeVar("K"); V = TypeVar("V")
class Comparable(Protocol):
    def __lt__(self, other) -> bool: ...
class LRU(Generic[K, V]):
    def __init__(self, cap: int): self.cap, self.data, self.hits, self.miss = cap, {}, 0, 0
    def get(self, k: K, make) -> V:
        if k in self.data: self.hits += 1; v = self.data.pop(k)
        else:
            self.miss += 1; v = make(k)
            if len(self.data) >= self.cap: self.data.pop(next(iter(self.data)))
        self.data[k] = v; return v
class SortedList(Generic[K]):
    def __init__(self, items=(), key=lambda x: x): self._k, self._v, self.key = [], [], key; [self.add(i) for i in items]
    def add(self, x): i = bisect.bisect_right(self._k, self.key(x)); self._k.insert(i, self.key(x)); self._v.insert(i, x); return self
    def __iter__(self): yield from self._v
    def __len__(self): return len(self._v)
    def __getitem__(self, i): return self._v[i]
    def __repr__(self): return f"{type(self).__name__}({self._v})"
    def irange(self, lo, hi): return self._v[bisect.bisect_left(self._k, lo):bisect.bisect_right(self._k, hi)]
class Vec:
    __slots__ = "x", "y"
    zero: ClassVar[Vec]
    def __init__(self, x=0.0, y=0.0): self.x, self.y = x, y
    def __add__(self, o): return Vec(self.x + o.x, self.y + o.y) if isinstance(o, Vec) else NotImplemented
    def __mul__(self, k): return Vec(self.x * k, self.y * k)
    __rmul__ = __mul__
    def __matmul__(self, o): return self.x * o.x + self.y * o.y
    def __neg__(self): return self * -1
    def __abs__(self): return math.hypot(self.x, self.y)
    def __eq__(self, o): return isinstance(o, Vec) and (self.x, self.y) == (o.x, o.y)
    def __hash__(self): return hash((self.x, self.y))
    def __iter__(self): return iter((self.x, self.y))
    def __bool__(self): return bool(self.x or self.y)
    def __repr__(self): return f"Vec({self.x:g}, {self.y:g})"
    def __format__(self, spec): return f"<{self.x:{spec}}, {self.y:{spec}}>"
Vec.zero = Vec()
class Shape(ABC):
    count: ClassVar[int] = 0
    registry: ClassVar[dict[str, type]] = {}
    def __init__(self, at: Vec): self.at = at; Shape.count += 1
    @property
    @abstractmethod
    def area(self) -> float: ...
    def moved(self, by: Vec): c = copy.copy(self); c.at = self.at + by; return c
    def __lt__(self, o): return self.area < o.area
    def __str__(self): return f"{self.__class__.__name__.lower()}@{self.at:.1f} area={self.area:.2f}"
class Circle(Shape):
    def __init__(self, at, r): super().__init__(at); self.r = r
    @property
    def area(self): return math.pi * self.r ** 2
class Rect(Shape):
    def __init__(self, at, w, h): super().__init__(at); self.w, self.h = w, h
    @property
    def area(self): return self.w * self.h
class Sq(Rect):
    def __init__(self, at, s): super().__init__(at, s, s)
@contextmanager
def section(title, log):
    log.append(f"<{title}>")
    try: yield log
    except ValueError as e: log.append(f"!{e}")
    finally: log.append(f"</{title}>")
c = LRU(3); print([c.get(n, lambda n: n * n) for n in (1, 2, 3, 1, 4, 2, 1)], c.hits, c.miss, list(c.data))
sl = SortedList([5, 1, 4, 1, 3]).add(2); print(sl, len(sl), sl[0], sl[-1], sl[1:3], 4 in sl, sl.irange(2, 4), max(sl), [*reversed(list(sl))], SortedList(["bb", "a", "ccc"], key=len))
v, w = Vec(3, 4), Vec(1, -2); print(v + w, 2 * v, v * 2 == 2 * v, v @ w, -v, abs(v), {v: 1}[Vec(3, 4)], [*v], bool(Vec.zero), f"{w:.2f}", sum([v, w], Vec.zero), functools.reduce(operator.add, [v] * 3), v != w)
for cls in (Circle, Rect, Sq): Shape.registry[cls.__name__.lower()] = cls
shapes = [Circle(Vec(), 1), Rect(Vec(1, 1), 2, 3.5), Sq(Vec(-1, 0), 2)]
for s in sorted(shapes): print(s, isinstance(s, Rect), type(s).__name__)
print(Shape.count, max(shapes), min(shapes, key=lambda s: abs(s.at)), shapes[1].moved(v), shapes[1].at, sorted(Shape.registry))
log = []
with section("a", log) as l: l.append("body"); l.append(str(len(log)))
with section("b", log): raise ValueError("oops")
try:
    with section("c", log): raise KeyError("k")
except KeyError as e: log.append(repr(e))
print(log)
try: v + 1
except TypeError as e: print(e)
try: Shape(Vec())
except TypeError as e: print("abstract:", str(e)[:38])
def primes() -> Iterator[int]:
    comps: dict[int, list[int]] = {}
    for n in itertools.count(2):
        if n in comps:
            for p in comps.pop(n): comps.setdefault(n + p, []).append(p)
        else: yield n; comps[n * n] = [n]
print(list(itertools.islice(primes(), 12)), next(p for p in primes() if p > 100), list(itertools.takewhile(lambda p: p < 20, primes())))
groups = {k: [*g] for k, g in itertools.groupby(sorted("banana split".replace(" ", "")), key=lambda ch: ch in "aeiou")}; print(groups, [a + b for a, b in itertools.pairwise("abcd")], list(itertools.accumulate([1, 2, 3, 4], operator.mul)))
print(*itertools.starmap(pow, [(2, 3), (3, 2)]), list(itertools.zip_longest("ab", "c", fillvalue="-")), len(list(itertools.product("ab", repeat=3))), [*itertools.batched("abcde", 2)], heapq.nsmallest(2, [5, 1, 4], key=lambda x: -x))
