import json, math
from functools import partial
b = partial(int, base=2); print(b("101"), [*map(b, ["1", "10"])])
p = partial(print, sep="-", end="!\n"); p(1, 2); p(); partial(print, "log:")("a", 3)
r = partial(round, ndigits=1); print(r(2.35), r(7))
s = partial(sorted, reverse=True); print(s([1, 3, 2]), s("hello"))
print(list(map(partial(pow, 2), [1, 2, 3])), list(map(partial(max, 3), [1, 5])), partial(min, 4, 9)(2), partial(max, key=len)(["a", "bcd"]))
dump = partial(json.dumps, indent=None, sort_keys=True); print(dump({"b": 1, "a": [1]}))
def scale(k, unit: str = "m"):
    f = partial(round, ndigits=k); return [f(x) for x in (1.234, 5.678)], unit
print(scale(1), scale(2))
def f(a, b=2, *, c=3): return a, b, c
g = partial(f, 1, c=9); print(g(), g(5), partial(math.pow, 2)(10), partial(math.isclose, 1.0, rel_tol=0.5)(1.4))
from operator import itemgetter
last = partial(sorted, key=lambda p: -p[1]); second = partial(max, key=itemgetter(1)); rows = [(1, 2), (0, 9)]; print(last(rows), second(rows))
try: b(5)
except TypeError as e: print("TypeError", e)
