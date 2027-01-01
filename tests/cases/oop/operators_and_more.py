import functools, operator, itertools, sys, os, io
from dataclasses import dataclass, fields, field, is_dataclass
from typing import overload, Final, Literal, TypedDict, Union, Optional, Callable, Iterable, Any
class P(TypedDict, total=False):
    x: int
    y: int
p: P = {"x": 1}; p["y"] = 2; print(p, p["x"] + p["y"])
class V:
    __slots__ = ("x", "y")
    def __init__(self, x=0, y=0): self.x, self.y = x, y
    def __add__(s, o): return V(s.x + o.x, s.y + o.y)
    def __mul__(s, k): return V(s.x * k, s.y * k)
    __rmul__ = __mul__
    def __neg__(s): return V(-s.x, -s.y)
    def __eq__(s, o): return isinstance(o, V) and (s.x, s.y) == (o.x, o.y)
    def __hash__(s): return hash((s.x, s.y))
    def __repr__(s): return f"V({s.x}, {s.y})"
    def __bool__(s): return bool(s.x or s.y)
    def __getitem__(s, i): return (s.x, s.y)[i]
    def __iter__(s): return iter((s.x, s.y))
    def __len__(s): return 2
    def __call__(s, n): return s * n
    def __contains__(s, v): return v in (s.x, s.y)
    def __matmul__(s, o): return s.x * o.x + s.y * o.y
    def __abs__(s): return (s.x ** 2 + s.y ** 2) ** 0.5
    def __round__(s, n=0): return V(round(s.x, n), round(s.y, n))
    def __format__(s, spec): return f"<{s.x:{spec}},{s.y:{spec}}>"
    def __int__(s): return int(s.x)
    def __lt__(s, o): return abs(s) < abs(o)
    def __iadd__(s, o): s.x += o.x; s.y += o.y; return s
    def __invert__(s): return V(s.y, s.x)
    def __divmod__(s, k): return V(s.x // k, s.y // k), V(s.x % k, s.y % k)
v = V(1, 2); w = 3 * v + V(1) ; print(w, -w, w[0], list(w), len(w), w(2), 6 in w, v @ w, abs(V(3, 4)), round(V(1.234, 5.678), 1), f"{w:03d}", int(w), sorted([w, v]), ~v, divmod(V(7, 9), 2), bool(V()))
v += V(1, 1); print(v, {v: 1}[V(2, 3)], max(v, w), sum([v, w], V()), functools.reduce(operator.add, [v, w, v]))
a, b = v; (c, d), *e = [v, 1, 2]; print(a, b, c, d, e)
def gen():
    try:
        for i in itertools.count(): 
            if (yield i) == "stop": return "stopped"
    finally: print("gen done")
g = gen(); next(g); next(g)
try: g.send("stop")
except StopIteration as s: print(s.value)
def deco(n=1, *, tag="t"):
    def outer(f):
        @functools.wraps(f)
        def inner(*a, **k):
            pass
            return [tag] * n + [f(*a, **k)]
        pass
        return inner
    return outer
@deco(2, tag="z")
def add(a, b=2, *c, d=4, **e): "doc"; return a + b + sum(c) + d + sum(e.values())
print(add(1), add(1, 2, 3, d=0, q=9), add.__name__)
print(*map(lambda a, b: a + b, [1, 2], [3, 4]), list(filter(None, [0, 1, "", "a"])), sorted("bAc", key=str.lower, reverse=True))
m = [[1, 2, 3], [4, 5, 6]]; print([list(r) for r in zip(*m)], [x for r in m for x in r if x % 2], {k: v for k, v in zip("ab", m)})
s = "Hello, World"; print(s[::-1], s[-5:], s.partition(", "), s.casefold(), s.center(20, "*"), s.find("o", 5), s.replace("l", "L", 2), s.split("o", 1), "%05.1f|%-5s|%x" % (3.14159, "ab", 255))
x = [3, 1, 2]; x.sort(); x[1:2] = [7, 8]; del x[0]; x.insert(0, 9); x.extend(range(2)); print(x, x.index(8), x.count(0), x.pop(), x[::2])
ds = {"b": 1, "a": 2}; ds |= {"c": 3}; ds.setdefault("d", []).append(1) if False else None; print(ds, sorted(ds, key=ds.get), list(ds.items())[0], ds.pop("b"), {**ds, "z": 0})
n = 0
def outer():
    global n; n += 1
    for i in range(3):
        for j in range(3):
            if j == 2: break
            if i == 1: continue
            n += i * j
        else: n += 100
    else: n += 1000
    return n
print(outer(), 7 // -2, -7 % 3, 2 ** 10, 2 ** -1, 1 / 3, 10 ** 18, 0.1 + 0.2, 1e16, 5e-324, float("inf"), round(2.5), round(-3.5), int("ff", 16), bin(10), ~5, 5 & 3 | 8 ^ 2, 1 << 5)
with io.StringIO() as buf:
    print("x", file=buf); print(repr(buf.getvalue()))
assert x, "msg"
try: assert not x, f"bad {x}"
except AssertionError as e: print("AE", e)
try: [][1]
except (IndexError, KeyError) as e: print(type(e).__name__, e)
try: {}["k"]
except LookupError as e: print(repr(e))
try: int("x")
except ValueError as e: print(e)
try: None.foo
except AttributeError as e: print(e)
