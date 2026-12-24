from collections import Counter
from dataclasses import dataclass
from typing import Any
import json
def any_of(x: Any) -> Any: return x
a: float = any_of(2); print("var", a)
def f(x: float) -> float: return x
print("param", f(any_of(2)), f(2), f(2.5))
@dataclass
class B: v: float = 0.0
print("field", B(any_of(2)), B(2), B(2.5))
xs: list[float] = []; xs.append(any_of(2)); xs.append(1.5); print("list", xs)
ys: list[float] = []; ys.extend(any_of([2, 3])); print("extend", ys)
d: dict[str, float] = {}; d["a"] = any_of(2); print("item", d)
e: dict[str, float] = {}; e.update(any_of({"a": 2})); print("update", e)
g: dict[str, float] = {}; g.update({"a": 2}); print("update typed", g)
h: dict[str, float] = {"q": 1.5}; h.update(any_of(Counter("a"))); print("counter", h)
k: dict[str, float] = json.loads('{"a": 2}'); print("json", k)
m = {"q": 1.5}; m.update(any_of({"a": 2})); print("no hint", m)
n = [1.5]; n.extend(any_of([2])); n += any_of([3]); n.append(any_of(4)); n[0] = any_of(5); print("list no hint", n, sum(n))
o = 1.5; o = any_of(3); print("plain", o)
p = {"q": 1.5}; p |= any_of({"a": 2}); print("|=", p)
q = {"q": 1.5} | any_of({"a": 2}); print("|", q, {**p, **any_of({"b": 3})})
r = {"q": 1.5}; r.update(any_of([("a", 2)])); r.update(any_of({"z": True}), y=4); print("pairs", r)
s: dict[str, float] = {"q": 1.5}; s.update(b=2); s.setdefault("c", any_of(3)); s["d"] = any_of(4); print("words", s)
t = {1.5}; t.update(any_of([2])); t |= any_of({3}); t.add(any_of(4)); print("set", sorted(t))
u = (1.5, 2.5); u += any_of((3,)); print("tuple", u)
from collections import defaultdict, deque, OrderedDict
v = defaultdict(float); v.update(any_of({"a": 2})); v["b"] += any_of(3); print("defaultdict", dict(v), v["c"])
w = deque([1.5]); w.extend(any_of([2])); w.appendleft(any_of(3)); w += any_of([4]); print("deque", w)
x = OrderedDict(a=1.5); x.update(any_of({"b": 2})); print("ordered", x)
y = [1.5, 2.5, 3.5]; y[1:2] = any_of([7, 8]); y.insert(0, any_of(9)); y[-1:] = any_of([1]); print("slice", y)
z = [0.5] * 2 + any_of([1]); print("concat", z, [*y, *any_of([2])], max(1.5, any_of(2)), sum(any_of([1, 2]), 0.0), min(any_of([3, 4]), default=1.5))
class Acc:
    total = 0.0
    def __init__(self) -> None: self.parts: dict[str, float] = {}; self.n = 0.0
    def load(self, data: Any) -> None: self.parts.update(data); self.n = data.get("n", 0.0); self.total += data.get("n", 1)
ac = Acc(); ac.load(json.loads('{"n": 2, "m": 1.5}')); print("class", ac.parts, ac.n, ac.total)
