"""Small everyday uses: arrays with range, dicts, formats, conditions, imports by name."""
import numpy as np
import math
from numpy import array, zeros, pi
import numpy.random as npr
from numpy.random import default_rng

def f(x: np.float64) -> np.float64:
    return x * 2

v: np.ndarray = array([1, 2, 3])
print(f(v[0]), f(np.float64(2)), pi, zeros(2), math.floor(v.mean()), v.max() == 3, "yes" if v[0] else "no")
npr.seed(3)
print(npr.rand(2), default_rng(1).integers(0, 10, 3))
print(np.array([[1, 2], [3, 4]]).tolist(), [x for x in v], {int(x): x for x in v}, dict(zip("abc", v)), set(v.tolist()), sorted(v, reverse=True), sum(v), max(v), min(v), len(v), list(v), tuple(v), any(v > 2), all(v > 0), list(enumerate(v)), list(reversed(v)), " ".join(map(str, v)), f"{v[0]:03d} {v.mean():.3f} {v} {v[1]!r}")
m = np.zeros((3, 3), dtype=int)
for i in range(3):
    for j, x in enumerate(v):
        m[i][j] += x * i
        m[i, j] -= 1
print(m, m[1][2], m[-1, -1], m.T[0], m[:, 1], m[1:, :2], m.shape[0] * m.shape[1], m.size // 2, [0] * m.shape[0], range(m.shape[1]))
x, y, z = v
a, *rest = v
print(x + y + z, a, rest, x if x > 1 else y, x < y < z, not m.any(), -v, v ** 2, 2 ** v, v @ v, v.dtype == np.int64, v.dtype == "int64", v.dtype == int, m is not None, v.astype(str) if False else "", isinstance(v, np.ndarray), type(v).__name__, type(v[0]).__name__)
words = ["a", "b", "c"]
print(words[v[0]], words[np.argmax(v)], "ab" * v[1], [1, 2, 3][v[0]:v[2]], round(v.mean(), 2), int(v.sum()), float(v[0]), str(v[0]), repr(v[0]), hash(v[0]) == hash(1), v[0] in (1, 2), v[0] in {1: 2}, {1: "one"}[v[0]])
while v.sum() > 1:
    v = v // 2
print(v, np.inf > 1e308, -np.inf, np.nan != np.nan, np.e)
try:
    if v:
        pass
except ValueError as e:
    print(e)
try:
    m[5]
except IndexError as e:
    print(e)
match = np.array_equal(m, m.copy())
assert match, "no"
