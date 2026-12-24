import math, re, os.path, struct, time, random
from collections import Counter, defaultdict, deque
from datetime import date, timedelta
from enum import Enum, IntEnum, StrEnum
class K(str, Enum):
    NUM = "num"; W = "word"
class V(int, Enum):
    A = 3; B = 5
class S(StrEnum):
    X = "ex"
class I(IntEnum):
    ONE = 1
k, v = K.NUM, V.A
def s(x: str) -> str: return x + "?"
def n(x: int) -> int: return x * 2
print(k in "num-word", "a num".startswith(k), "a num".replace(k, "x"), "a num b".split(k), "num num".count(k), {"num": 1}.get(k), {"num": 1}.get(k, 0), k * 2, "num" + k, k + S.X, "a num".find(k), "num" in {k}, {k} == {"num"}, set([k, "num"]))
print(sorted([k, "abc", "z"]), max(k, "aa"), re.match(k, "number") is not None, re.sub(k, S.X, "num!"), os.path.join("d", S.X), s(k), k < "o", k != "num", "num" == k, hash(k) == hash("num"), k[1:], k[-1], len(k), k.title(), k.encode(), "%s|%s" % (k, S.X), "{}|{}".format(k, S.X), "|".join([k, "a", S.X]), str.upper(k))
print(range(v), [0] * v, math.sqrt(V.A), round(v), v in range(5), v / 2, divmod(v, 2), v & 1, bin(v), chr(v + 64), "%d %x %s" % (v, v, v), [1, 2, 3, 4][v:], [1, 2, 3, 4][v], min(v, 5), max(v, V.B), sum([v, 2]), v ** 2, abs(v), pow(v, 2), bool(v), v.bit_length(), -v, ~v, v // 2, 7 % v, 2 ** v, v == 3.0, v < 3.5, {3: "x"}[v], n(v), int(v), float(v), str(I.ONE), f"{I.ONE:>3}|{v!s:>5}|{I.ONE + v}")
print("abc"[I.ONE], (1, 2, 3)[I.ONE], b"abc"[I.ONE], list(range(I.ONE, V.B, I.ONE)), date(2024, I.ONE, v), timedelta(days=v), struct.pack("B", v), math.gcd(6, v), "ab" * I.ONE, deque(range(9), maxlen=v), Counter({k: 2})["num"], "x".rjust(v, "."), "x".zfill(v), bytes(I.ONE), [*"abc"].pop(I.ONE), round(2.3456, I.ONE), int("11", v), "a,b,c,d,e".split(",", v), math.factorial(v), format(int(v), "03d"))
dd = defaultdict(int); dd[k] += v; dd["num"] += 1; print(dd["num"], len(dd), [x for x in dd], isinstance(next(iter(dd)), K))
total = 0
for x in (v, I.ONE, 2): total += x
print(total, any(x == 3 for x in V), [x for x in V if x > 3], V(3) is v, V.A + V.B, type(V.A + V.B).__name__, type(k + "").__name__, type(k.lower()).__name__, repr(k.lower()), K("word").value.upper(), k.name.lower())
xs = [5, 4, 3, 2, 1]; xs[v] = 9; xs[I.ONE] += v; del xs[I.ONE - 1]; xs.insert(I.ONE, v); print(xs, [type(x).__name__ for x in xs], xs.index(9), xs.count(3), 3 in xs, v in xs, v in [1, 3], k in ["num"], "num" in [k])
try: print(k + 1)
except TypeError as e: print(e)
try: print(v + "a")
except TypeError as e: print(e)
