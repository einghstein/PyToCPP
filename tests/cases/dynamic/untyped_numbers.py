"""Untyped values meeting typed containers: ints, bools and floats must keep what they are."""
import json
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Optional
data = json.loads('{"i": 2, "f": 2.0, "b": true, "n": null, "li": [1, 2], "lf": [1.0, 2], "s": "x", "d": {"k": 1}, "big": 1e3, "neg": -0.0}')
@dataclass
class Row:
    price: float = 0.0
    count: int = 0
    prices: list[float] = field(default_factory=list)
    table: dict[str, float] = field(default_factory=dict)
    maybe: Optional[float] = None
rows = [Row(data["i"], data["f"]), Row(data["f"], data["i"], data["li"], data["d"], data["i"]), Row(price=data["b"], prices=data["lf"], maybe=data["n"])]
print(rows)
def mean(xs: list[float]) -> float: return sum(xs) / len(xs)
def first(xs: list[float]) -> float: return xs[0]
def total(xs: list[float], start: float = 0.0) -> float:
    for x in xs: start += x
    return start
print(mean(data["li"]), first(data["li"]), first(data["lf"]), total(data["li"]), total([data["i"], 1]), first([data["i"], 2.5]))
grid = [[0.0] * 2 for _ in range(2)]; grid[0][1] = data["i"]; grid[1] = data["li"]; print(grid)
pairs = [(1, 2.5)]; pairs.append((data["i"], data["i"])); pairs += [tuple(data["li"])]; print(pairs, sorted(pairs), dict(pairs))
best = {"a": 1.5}; best["b"] = max(best["a"], data["i"]); best["c"] = min(9, data["i"]); best["d"] = data["i"] if data["b"] else 1.5; print(best)
acc = defaultdict(float); acc["x"] += data["i"]; acc["y"] = data["i"]; print(dict(acc)); cnt = Counter(); cnt["a"] += data["i"]; cnt.update({"a": data["i"]}); print(cnt, cnt.total())
a, b = data["i"], 1.5; a, b = b, a; print(a, b); c = [1.5, 2.5]; c[0], c[1] = data["li"]; print(c)
for x in [1.5, data["i"], 3]: print(x, end=" ")
print([x for x in (0.5, data["i"])], [*c, data["i"]], {data["i"], 1.5} == {2, 1.5}, {data["f"]: 1, 1.5: 2}, (0.5, data["i"]))
s = 0.0; s = s + data["i"]; t = 1.5; t = data["i"] * 2; u = 0; u += data["f"]; v = 0; v = v or data["i"]; w = 1.5 and data["i"]; print(s, t, u, v, w, data["big"], data["neg"], abs(data["neg"]))
ns = {"z": 1}; ns["f"] = data["f"]; ns.update(data["d"]); ns.setdefault("q", data["f"]); print(ns); q = deque([1], maxlen=3); q.extend(data["lf"]); print(q)
fs = [1.5]; fs = fs + data["li"]; fs[0:1] = data["li"]; print(fs, fs.index(2), fs.count(1)); print(list(map(float, data["li"])), list(zip([0.5], data["li"])), list(enumerate(data["lf"])))
print(round(data["f"]), round(data["i"], 1), divmod(data["i"], 1.5), data["i"] / 1, data["i"] // 1, data["f"] // 1, data["i"] ** 2, data["i"] ** -1, data["b"] + 1, -data["b"], f"{data['i']:.1f} {data['i']} {data['f']}")
