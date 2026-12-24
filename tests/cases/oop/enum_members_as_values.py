from enum import Enum, IntEnum, IntFlag, StrEnum, auto
from typing import Any
import json
class Kind(str, Enum):
    NUM = "num"; WORD = "word"
    @property
    def short(self) -> str: return self.value[0]
class Level(int, Enum):
    LOW = 1; HIGH = 3
class S(StrEnum):
    A = auto(); B = "bee"
class I(IntEnum):
    ONE = 1
class Fl(IntFlag):
    R = 1; W = 2
class Plain(Enum):
    X = "x"
k = Kind.NUM
print(k, repr(k), f"{k}", str(k), k.value, k.name, k == "num", "num" == k, k == Kind("num"), k + "!", len(k), k.upper(), k[0], k in ("num", "z"), {"num": 1}[k], {k: 2}["num"], k.short, k is Kind.NUM, k.startswith("n"), "-".join([Kind.NUM, Kind.WORD]), sorted(Kind), Kind["WORD"], [m.value for m in Kind])
v = Level.LOW
print(v, repr(v), f"{v}", int(v), v + 1, v < Level.HIGH, v < 2, max(Level), sum(Level), [10, 20, 30][v], v == 1, {1: "a"}[v], -v, v * 2.5, list(range(Level.HIGH)))
print(json.dumps({"k": k, "v": v, "l": [S.A, I.ONE]}), json.dumps({k: 1}))
things: list[Any] = [k, v, S.A, I.ONE, Fl.R | Fl.W, Plain.X, "s", 4, True, None, 2.5]
for t in things:
    print(t, isinstance(t, str), isinstance(t, int), isinstance(t, (int, str)), isinstance(t, Enum), isinstance(t, Kind), end=" | ")
    match t:
        case bool(): print("bool")
        case str(x) if len(x) > 3: print("long str", repr(x))
        case str(x): print("str", repr(x), type(x).__name__)
        case int(x): print("int", repr(x), x + 1)
        case _: print("other", t)
def show(x) -> str:
    if isinstance(x, str): return f"{x!r}/{x}/{x.upper()}"
    if not isinstance(x, int): return "-"
    return f"{x!r}/{x + 1}"
print([show(t) for t in things])
classes = (str, int)
print([isinstance(t, classes) for t in things], [issubclass(Kind, str), issubclass(Kind, int), issubclass(I, int), issubclass(Plain, str), issubclass(S, (int, str))])
print("%s %d %s" % (k, v, S.B), "{} {:>4}|{:<6}|".format(k, S.B, S.A), type(k).__name__, hash(k) == hash("num"))
try: Kind("zzz")
except ValueError as e: print(e)
