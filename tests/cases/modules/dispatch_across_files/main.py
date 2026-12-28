"""singledispatch and singledispatchmethod with classes from another file and from the library."""
import collections, datetime
from collections.abc import Iterable, Sequence
from functools import singledispatch, singledispatchmethod
from fractions import Fraction
import shapes
from shapes import Shape as S, Circle

class Ring(Circle):
    def __init__(self, hole): self.hole = hole

Base = shapes.Shape

class Shower:
    def __init__(self, mark): self.mark = mark
    @singledispatchmethod
    def show(self, x, depth=0):
        "Anything."
        return f"{self.mark}{'  ' * depth}{type(x).__name__}?"
    @show.register
    def _(self, x: Base, depth=0): return f"{self.mark}shape"
    @show.register
    def _(self, x: Circle, depth=0): return f"{self.mark}circle"
    @show.register
    def _ring(self, x: Ring, depth=0): return f"{self.mark}ring {x.hole}"
    @show.register(int)
    @show.register(float)
    def _(self, x, depth=0): return f"{self.mark}number {x + depth}"
    @show.register
    def _(self, x: bool, depth=0): return f"{self.mark}bool {x}"
    @show.register
    def _(self, x: list, depth=0): return "[" + ", ".join(self.show(i, depth + 1) for i in x) + "]"

class Loud(Shower):
    def _ring(self, x, depth=0): return "never asked"
    def show(self, x, depth=0): return super().show(x, depth).upper()

for s in (Shower("-"), Loud("+")):
    print([s.show(v) for v in [S(), Circle(), Ring(3), 5, 2.5, True, "t", [1, [Ring(1), None]]]], s.show(4, 1), s.show("a", depth=2))
print(Shower("")._ring(Ring(9)), Loud("")._ring(Ring(9)))

@singledispatch
def problem(e): return "none"
@problem.register
def _(e: Exception): return "exception"
@problem.register
def _(e: ValueError): return "value"
@problem.register
def _(e: LookupError): return "lookup"
@problem.register
def _(e: KeyError): return "key"
for e in (ValueError(), KeyError(1), IndexError(), OSError(), UnicodeError(), 3): print(problem(e))

@singledispatch
def day(d): return "?"
@day.register
def _(d: datetime.date): return "date"
@day.register
def _(d: datetime.datetime): return "datetime"
print(day(datetime.date(2026, 1, 2)), day(datetime.datetime(2026, 1, 2)), day(Fraction(1, 2)))
@singledispatch
def table(d): return "?"
@table.register
def _(d: dict): return "dict"
@table.register
def _(d: collections.Counter): return "counter"
print(table({}), table(collections.Counter("ab")), table(1))


class It:
    def __iter__(self): return iter([1])
@singledispatch
def items(x): return "?"
@items.register
def _(x: Iterable): return "iterable"
@items.register
def _(x: Sequence): return "sequence"
@items.register
def _(x: list): return "list"
@items.register
def _(x: It): return "It"
print([items(x) for x in (3, [1], (1,), {1}, It(), "a")])
