import math, random
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from functools import partial
def parts(s, sep="-"): return [int(x) for x in s.split(sep)]
print(date(*parts("2024-05-06")), date(*map(int, "2023-1-2".split("-"))), datetime(*parts("2024-05-06")), datetime(*parts("2024 5 6 7 8", " ")), datetime(2024, *[1, 2]))
print(date.max, date.min, datetime.max, datetime.min, time.max, timedelta.max, timedelta.min, date.resolution, datetime.resolution, date(2024, 1, 1).max)
for xs in ([5], [1, 4], [1, 10, 3], [], [1, 2, 3, 4]):
    try: print(list(range(*xs)))
    except TypeError as e: print(e)
r = random.Random(3); opts = {"d": (2, 3), "e": [7, 7]}
print(r.randint(*opts["e"]), 2 <= r.randint(*opts.get("d", (1, 2))) <= 3, r.randint(*(4, 4)))
print("a-b".replace(*["-", "+"]), "a-b-c".replace("-", *["+"]), divmod(*[17, 5]), pow(*[2, 10]), pow(*[2, 10, 7]), Fraction(*[3, 6]), math.atan2(*[0.0, 1.0]), abs(*[-3]), round(*[2.567]), isinstance(*[3, int]) if False else "")
for bad in ([1], [1, 2, 3, 4]):
    try: print(date(*bad))
    except TypeError as e: print("TypeError")
def f(a, b, c=3): return [a, b, c]
class Box:
    def __init__(self, fn, **more): self.fn, self.more = fn, more
    def go(self, *a): return self.fn(*a)
bs = [Box(partial(f, 1)), Box(partial(f, 1, 2)), Box(partial(f, 1, c=5)), Box(f)]
print(bs[0].go(8), bs[1].go(), bs[2].go(4), bs[3].go(1, 2))
class Pair:
    size = (3, 5)
    def __init__(self): self.span = 2, 6
    def cells(self): return list(range(*self.span)), list(range(*self.size)), math.hypot(*self.span)
print(Pair().cells())
sets = [{1, 2, 3}, {2, 3, 4}, {3, 2, 9}]
print(set.intersection(*sets), sorted(set.union(*sets)), set.intersection(*(s for s in sets if 4 not in s)), set.difference(*sets), frozenset.union(*[frozenset("a"), frozenset("a")]), set().union(*[{5}]))
def inter(groups):
    try: return set.intersection(*groups)
    except TypeError: return None
print(inter([]), inter([{1}]), inter(iter(sets)), set.intersection(*map(set, ["abc", "cb", "bcd"])) == {"b", "c"})
