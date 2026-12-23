import random
import itertools
from functools import lru_cache, reduce, partial
from collections import Counter, OrderedDict
from bisect import insort, bisect_left

random.seed(2024)
xs = [random.randint(1, 100) for _ in range(12)]
print(xs, round(random.random(), 12), random.choice("abcdef"), random.sample(range(50), 5))
random.shuffle(xs)
print(xs, f"{random.gauss(0, 1):.10f}")
print(list(itertools.accumulate([3, 1, 4, 1, 5], max)), list(itertools.accumulate([1, 2, 3])))
print([k + str(len(list(g))) for k, g in itertools.groupby("aaabbc")])
print(list(itertools.product([1, 2], "ab")), list(itertools.combinations([1, 2, 3], 2)))
print(list(itertools.islice(itertools.count(5, 5), 3)), list(itertools.chain([1], [2, 3])))
@lru_cache(maxsize=None)
def lev(a, b):
    if not a or not b:
        return len(a) + len(b)
    return min(lev(a[1:], b) + 1, lev(a, b[1:]) + 1, lev(a[1:], b[1:]) + (a[0] != b[0]))
print(lev("kitten", "sitting"), lev.cache_info().currsize > 0)
c = Counter("mississippi")
print(c.most_common(2), c["z"], sorted((c + Counter("sip")).items()), sum(c.values()))
od = OrderedDict([("a", 1), ("b", 2)])
od.move_to_end("a")
print(list(od.items()), reduce(lambda a, b: a * b, range(1, 8)))
s = []
for v in [5, 2, 8, 2]:
    insort(s, v)
print(s, bisect_left(s, 5), partial(int, base=2)("1011") if False else int("1011", 2))
