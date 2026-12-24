import copy, json
from collections import Counter, OrderedDict, defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum, IntEnum
from fractions import Fraction
from pathlib import Path
from typing import Any, NamedTuple
class C(Enum): R = 1
class I(IntEnum): Z = 0; T = 2
class P(NamedTuple): x: int; y: int
@dataclass(frozen=True)
class D: a: int = 0
class E(KeyError): pass
def values() -> list[Any]:
    return [None, True, False, 0, 2, -1, 2.0, 0.0, "", "ab", b"", b"ab", bytearray(b"ab"), [], [1, 2], (), (1, 2), P(1, 2), {}, {"a": 1}, {1, 2}, set(), frozenset({1, 2}),
            Counter("ab"), Counter(), OrderedDict(a=1), defaultdict(int, a=1), deque([1, 2]), range(3), range(0), C.R, I.Z, I.T, D(), D(1), E("k"), Fraction(2), Fraction(1, 2),
            date(2024, 1, 2), datetime(2024, 1, 2), timedelta(0), timedelta(1), Path("ab"), D]
vs = values()
def tests(x: Any) -> str:
    r = [isinstance(x, bool), isinstance(x, int), isinstance(x, float), isinstance(x, str), isinstance(x, bytes), isinstance(x, bytearray), isinstance(x, list), isinstance(x, tuple),
         isinstance(x, dict), isinstance(x, set), isinstance(x, frozenset), isinstance(x, Counter), isinstance(x, OrderedDict), isinstance(x, defaultdict), isinstance(x, deque), isinstance(x, range),
         isinstance(x, Enum), isinstance(x, IntEnum), isinstance(x, P), isinstance(x, D), isinstance(x, LookupError), isinstance(x, Exception), isinstance(x, Fraction), isinstance(x, date),
         isinstance(x, datetime), isinstance(x, timedelta), isinstance(x, Path), isinstance(x, (int, str)), isinstance(x, int | float), isinstance(x, object), callable(x), x is None, not x]
    return "".join("1" if b else "." for b in r)
for x in vs: print(tests(x), type(x).__name__)
print()
def exact(x: Any) -> str:
    r = [type(x) is int, type(x) is bool, type(x) is str, type(x) is dict, type(x) == list, type(x) is tuple, type(x) is float, type(x) is set, type(x) is P, type(x) is D, type(x) in (int, str)]
    return "".join("1" if b else "." for b in r)
print(" ".join(exact(x) for x in vs))
for i, a in enumerate(vs): print("".join("=" if a == b else "." for b in vs), "".join("!" if a != b else "." for b in vs) .count("!"), a in vs[i:], vs.index(a) if a in vs else -1)
def h(x: Any) -> str:
    try: hash(x); return "h"
    except TypeError as e: return str(e)
print([h(x) for x in vs])
def size(x: Any) -> str:
    try: return str(len(x))
    except TypeError as e: return str(e)
plain = [x for x in vs if not isinstance(x, IntEnum)]
print([size(x) for x in plain])
def loop(x: Any) -> str:
    try: return str(sorted(map(str, x)))
    except TypeError as e: return str(e)
print([loop(x) for x in plain])
def lt(a: Any, b: Any) -> str:
    try: return "<" if a < b else ">" if a > b else "="
    except TypeError as e: return "x"
no = [x for x in vs if not isinstance(x, Counter)]
for a in no: print("".join(lt(a, b) for b in no))
def js(x: Any) -> str:
    try: return json.dumps(x)
    except TypeError as e: return str(e)
print([js(x) for x in vs])
for x in vs[:-1]:
    y = copy.deepcopy(x); z = copy.copy(x)
    print(repr(y) == repr(x), type(y) is type(x), repr(z) == repr(x), end=" ")
print(); print([str(x) for x in vs[:-1]]); print([repr(x) for x in vs[:-1]]); print([f"{x!s:>4}" for x in vs[:10]])
