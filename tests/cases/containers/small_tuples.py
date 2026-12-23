# Tuples of any length whose items are numbers: short ones are stored without the heap.
import copy
import itertools
import json
import random
from collections import Counter, defaultdict, deque


def upto(n, kind=int):
    return tuple(kind(i) for i in range(n))


def total(*numbers):
    return numbers, sum(numbers), len(numbers)


for n in range(6):
    t = upto(n)
    f = upto(n, float)
    b = upto(n, bool)
    print(t, f, b, len(t), bool(t), hash(t) == hash(tuple(list(t))), t == f, t == b, t < (1,), repr(b))
    print(t[:2], t[::-1], t[-1:], t + t, t * 2, (t + (9,))[-1], sum(t), max(t, default=None), 3 in t, t.count(1))
    print(*t, sep="-")
    print(json.dumps({"t": t, "b": b}), "%s|%r" % (t, f), f"{t}", str(b), sorted(t, reverse=True))
    print(copy.copy(t) == t, copy.deepcopy([t]) == [t], list(reversed(t)), list(enumerate(t))[-2:])
    print(total(*t), dict(zip(t, f)), list(itertools.chain(t, f))[:4], [x * 2 for x in t])

grid = {}
for x in range(4):
    for y in range(4):
        grid[tuple([x, y])] = x * y
print(grid[(2, 3)], grid[2, 3], (3, 3) in grid, (4, 4) in grid, len(grid), max(grid), min(grid, key=lambda p: -grid[p]))
seen = {upto(n % 5) for n in range(20)}
print(sorted(seen), len(seen), upto(3) in seen, upto(5) in seen)
count = Counter(upto(n % 4) for n in range(10))
print(count.most_common(2), count[()], count[(0, 1)])
where = defaultdict(list)
for n in range(7):
    where[upto(n % 3)].append(n)
print(dict(where))
queue = deque([upto(1)])
while queue:
    head = queue.popleft()
    if len(head) < 5:
        queue.append(head + (len(head) * 2,))
print(head, head[3], head[-2:])
mix = [upto(2), upto(5), (), upto(3)]
mix.sort(key=len, reverse=True)
print(mix, sorted(mix), min(mix), max(mix))
rng = random.Random(4)
print(rng.choice(mix), rng.sample(mix, 2))
a, *rest = upto(5)
c, d = upto(2)
print(a, rest, c, d)
anything = [upto(2), "x", upto(4), None, 3]
print(anything, anything[0] == (0, 1), anything[0][1], isinstance(anything[2], tuple), type(anything[0]).__name__)
again = anything[0]
print(again + (5,), len(again), again in seen, {again: 1})
for bad in (lambda: upto(2)[2], lambda: upto(5)[7], lambda: upto(1).index(4), lambda: upto(2) + [1], lambda: upto(2) < 3):
    try:
        print(bad())
    except (IndexError, ValueError, TypeError) as e:
        print(type(e).__name__, e)
nan = float("nan")
pair = tuple([nan, 1.0])
print(pair, pair != tuple([nan, 1.0]), -0.0 == 0.0, tuple([-0.0, 0.0]) == tuple([0.0, 0.0]))
old = upto(3)
new = old
new += (7,)
old, new = new, old
print(old, new)
