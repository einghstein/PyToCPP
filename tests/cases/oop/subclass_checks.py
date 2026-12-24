class A:
    @classmethod
    def above(cls, *_): return issubclass(B, cls), issubclass(cls, B), issubclass(cls, (int, A)), issubclass(cls, cls)
    @classmethod
    def mine(cls, xs): return [x for x in xs if isinstance(x, cls)]
    def __eq__(self, o): return isinstance(o, type(self))
class B(A): pass
class E(ValueError): pass
print(A.above(), B.above(), len(A.mine([A(), B(), 1])), len(B.mine([A(), B(), 1])), issubclass(E, ValueError), issubclass(E, (KeyError, Exception)), issubclass(bool, int))
class V:
    def __init__(self, *xs): self.xs = xs
    def __eq__(self, other):
        if not isinstance(other, type(self)): return NotImplemented
        return self.xs == other.xs
    def like(self, others): return [isinstance(o, self.__class__) for o in others], [isinstance(o, (type(self), int)) for o in others]
class W(V): pass
class X(W):
    def __init__(self): super().__init__(1, 2)
class P:
    def same(self, o): return isinstance(o, type(self)) or isinstance(o, str)
    def deep(self): return (lambda o: isinstance(o, type(self)))
v, w, x = V(1, 2), W(1, 2), X()
print(v == w, w == v, w == x, x == w, v == 3, v != w, x == X(), V(1) == V(2))
for a in (v, w, x): print(a.like([v, w, x, 5, None]))
print(P().same(P()), P().same(v), P().same("s"), P().deep()(P()), P().deep()(1))
from collections import Counter, OrderedDict, defaultdict
from datetime import date, datetime
from enum import Enum, IntEnum
from typing import NamedTuple
class N(IntEnum): A = 1
class Q(NamedTuple): a: int
print(issubclass(int, object), issubclass(A, object), issubclass(E, object), issubclass(int, bool), issubclass(N, int), issubclass(N, Enum), issubclass(N, bool), issubclass(Q, tuple), issubclass(Q, list), issubclass(str, (int, str)), issubclass(float, int))
print(issubclass(datetime, date), issubclass(date, datetime), issubclass(FileNotFoundError, OSError), issubclass(OSError, IOError), issubclass(KeyError, LookupError), issubclass(IndexError, KeyError), issubclass(ZeroDivisionError, ArithmeticError), issubclass(KeyboardInterrupt, Exception), issubclass(StopIteration, Exception), issubclass(UnicodeDecodeError, ValueError), issubclass(RecursionError, RuntimeError), issubclass(ModuleNotFoundError, ImportError), issubclass(TimeoutError, OSError), issubclass(NotImplementedError, RuntimeError))
print(issubclass(Counter, dict), issubclass(OrderedDict, dict), issubclass(defaultdict, dict), issubclass(dict, defaultdict), isinstance(Counter(), dict), isinstance(defaultdict(int), dict), isinstance(datetime(2024, 1, 2), date), isinstance(date(2024, 1, 2), datetime), isinstance(N.A, int), isinstance(Q(1), tuple))
xs = [Counter("a"), defaultdict(list), OrderedDict(), {}, datetime(2024, 1, 2), date(2024, 1, 2), True, N.A, Q(1), E("x")]
print([[isinstance(x, c) for x in xs] for c in (dict, int, date, tuple, ValueError)])
makers = {"date": date, "int": int, "dict": dict}
print(makers["date"](2024, 5, 6), makers["int"]("7"), makers["dict"]())
try: makers["date"]("a", 1, 1)
except TypeError as e: print("TypeError")
