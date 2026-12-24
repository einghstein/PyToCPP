import json
from typing import NamedTuple
from collections import namedtuple
class P(NamedTuple):
    x: int
    y: float = 1.5
Q = namedtuple("Q", "a b")
class R(P):
    def s(self): return self.x
def kind(v): return isinstance(v, tuple), isinstance(v, P), isinstance(v, (list, tuple)), type(v).__name__
vals = [P(1), Q(1, "z"), (1, 2), [3], R(4), "s"]
for v in vals: print(kind(v), v)
print(isinstance(P(1), tuple), isinstance(Q(1, 2), tuple))
print(json.dumps(P(1)), json.dumps([P(1), Q(2, P(3, 4.0))]), json.dumps({"p": P(5), "d": {"q": Q(None, True)}}, indent=1))
print("%s %s" % P(1, 2.0), "%d-%d" % Q(3, 4), P(1, 2) == (1, 2), (1, 2) == P(1, 2), P(1, 2) in [(1, 2)], {P(1, 2): 1}[(1, 2)], P(1, 2) + (3,), (0,) + P(1, 2), P(1, 2) + P(3, 4), P(1, 2) * 2, P(1, 2) < (1, 3), hash(P(1, 2)) == hash((1, 2)))
anyv = vals[0]; print(anyv == (1, 1.5), (1, 1.5) == anyv, len(anyv), anyv[0], anyv[-1], list(anyv), anyv[0:1], 1 in anyv, tuple(anyv), [*anyv], max(anyv), sorted(vals[:3], key=lambda t: t[0])[0])
a, b = anyv; print(a, b, vals.index((1, 1.5)), str(anyv), f"{anyv}")
match anyv:
    case P(x, y): print("P", x, y)
