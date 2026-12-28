"""`dict.get()` of a dict whose values are tuples: a tuple or None."""
from itertools import zip_longest
D = {"a": (1, 2), "b": (3, 4)}
E = {"a": (1, "x"), "b": (3, "y")}
P: dict[str, tuple[int, int]] = {}
def a(k):
    p = D.get(k)
    return p is None
def b(k):
    p = D.get(k, None)
    if p is None: return 0
    x, y = p
    return p[1] + x * y
def c(k):
    p = E.get(k)
    if p is None: return "0"
    return p[1]
def d(k):
    p = D[k] if k in D else None
    if p is None: return 0
    return p[1]
def e(k):
    if (q := D.get(k)) is not None and q[0] > 1:
        return q, len(q), q == (3, 4), hash(q) == hash((3, 4)), sorted([q, (1, 1)])
    return None
def f(k):
    return D.get(k)
print([(a(k), b(k), c(k), d(k), e(k), f(k)) for k in "abc"])
print(D.get("a"), D.get("z"), D.get("a", (0, 0)), D.get("q", (5, 6)), D.pop("a", None), D.pop("a", None), P.get("x"))
print(list(zip_longest([(1, 2), (3, 4)], "a", [1.5, 2.5, 3.5])))
for i, (u, v) in enumerate(zip_longest([(1, 2)], [(3, 4), (5, 6)])): print(i, u, v)
best = {(1, 2): (3, 4)}
cur = best.get((1, 2))
while cur is not None:
    print(cur)
    cur = best.get(cur)
