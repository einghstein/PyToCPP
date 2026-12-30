"""abs, round and divmod of numbers of arrays, and what cannot be converted."""
import math
import numpy as np

print(abs(np.array([-1, 2])), abs(np.float64(-1.5)), repr(abs(np.int8(-3))), round(np.float64(2.5)), round(np.int64(5)), repr(round(np.float64(2.567), 1)), repr(round(np.int64(55), -1)), divmod(np.int64(7), 2), divmod(np.array([7, 8]), 3))
for f in (lambda: round(np.bool_(True)), lambda: round(np.array([2.5])), lambda: range(np.float64(3)), lambda: float(np.array([1, 2])), lambda: round(np.float64(float("nan")))):
    try:
        print(f())
    except (TypeError, ValueError) as e:
        print(type(e).__name__, e)
def root(x):
    return math.sqrt(x) + math.floor(x)
print(root(4), root(np.float64(6.25)), root(np.int64(9)), math.hypot(np.float64(3), 4), math.isclose(np.float64(1), 1.0), math.isnan(np.nan), math.exp(np.zeros(1)[0]))
values = [np.float64(1.5), 2.5, 3]
print(sum(values), max(values), [v * 2 for v in values], sorted(values, reverse=True))
d = {}
for w in np.array([1, 2, 1, 3, 1]):
    d[w] = d.get(w, 0) + 1
print(d, {k: v for k, v in d.items() if v > 1}, set(np.array([1, 1, 2])), 1 in d, d[1])
import random
random.seed(1)
print(random.choice(np.arange(5)), np.array([random.random() for _ in range(2)]), np.array([i * i for i in range(5)]), np.array([(1, 2), (3, 4)]), np.array(range(4)), np.array([[1.5, 2], [3, 4]]), np.array([np.arange(3), np.arange(3)]), np.array({1: 2}.get(1)))
grid = [[0] * 3 for _ in range(2)]
g = np.array(grid)
g[1, 2] = 7
print(g, g.tolist(), np.array(grid, dtype=float), np.array([]).shape, np.array([[]]).shape)
def stats(data):
    data = np.asarray(data)
    return {"mean": data.mean(), "std": data.std(), "n": len(data), "max": data.max()}
print(stats([1, 2, 3, 4]), stats(np.array([1.0, 5.0])))
opt = None
if opt is None:
    opt = np.zeros(2)
print(opt, opt is not None, opt == [0, 0])
a, b = np.arange(4), np.arange(4, 8)
for i in range(len(a)):
    a[i] = b[i] - a[i] * 2
print(a, "sum:", a.sum(), "text " + str(a[0]) + str(a), f"{a}", f"{a.mean():.3f} {a.sum():>6}", "%d %s" % (a[1], a))
print(*a, sep=",")
t = tuple(a)
print(t, list(a), a.tolist(), tuple(a.shape), a.shape == (4,), a.shape[0] * 2, np.zeros(a.shape), np.zeros((len(a), 2)).shape)
while a[0] > 0:
    a[0] -= 1
print(a, np.max([1, 5, 3]), np.sum([[1, 2], [3, 4]], axis=1), np.mean([1, 2, 3, 4]), np.array([1, 2]) * np.array([[1], [2]]))
lo, hi = np.float64("inf"), -np.inf
for v in (3, 1, 2):
    lo = min(lo, v)
    hi = max(hi, v)
print(lo, hi, np.array([3, 1]).argmin(), np.int64(3) == 3.0, np.array([1, 2]).sum() == 3, 1 if np.array(5) > 3 else 0)
