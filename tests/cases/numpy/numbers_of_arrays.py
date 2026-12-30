"""np.float64 and the like together with Python: math, dicts, formats, isinstance."""
import math
import numpy as np

x = np.array([0.0, 0.5, 1.0, 2.0])
n = np.array([-3, 0, 4])
for g in (np.sqrt, np.exp, np.sin, np.cos, np.tan, np.arctan, np.sinh, np.cosh, np.tanh, np.log1p, np.expm1, np.exp2, np.cbrt, np.square, np.floor, np.ceil, np.trunc, np.rint, np.sign, np.negative, np.absolute, np.deg2rad, np.rad2deg):
    print(np.round(g(x), 12))
print(np.log(x[1:]), np.log2(x[1:]), np.log10(x[1:]), np.arcsin(x[:3]), np.arccos(x[:3]), np.reciprocal(x[1:]), np.abs(n), np.fabs(n), np.invert(n), np.logical_not(n), np.sign(n))
print(np.add(n, 1), np.subtract(n, 1), np.multiply(n, 2.5), np.divide(n, 2), np.floor_divide(n, 2), np.mod(n, 5), np.fmod(n, 2), np.power(n, 2), np.maximum(n, 1), np.minimum(n, x[:3]), np.arctan2(n, 1), np.hypot(n, 4), np.copysign(1.0, n))
print(np.bitwise_and(n, 6), np.bitwise_or(n, 1), np.bitwise_xor(n, 1), np.left_shift(n, 1), np.right_shift(n, 1), np.logical_and(n, [1, 1, 0]), np.logical_or(n, 0), np.logical_xor(n, 1), np.equal(n, 0), np.less(n, 1), np.greater_equal(n, 0))
s = np.sqrt(2.0)
print(s, repr(s), type(s).__name__, math.sqrt(x[3]), math.floor(x[1]), float(s) + 1, s * 2, 2 / s, s > 1, -s, s ** 2, int(s), str(s), f"{s:.3f}", f"{s}", "%.2f" % s, "{:8.2f}|".format(s))
i = np.int64(7)
print(i // 2, i % 4, i / 2, i ** 2, i & 3, i << 1, -i, ~i, divmod(int(i), 2), [10, 20, 30][np.int64(1)], list(range(np.int64(3))), "ab" * np.int64(2), hash(i) == hash(7), {7: "seven"}[i], i == 7, i in [5, 7])
total = 0
for v in np.arange(5):
    total += v
print(total, repr(total), sum([np.float64(0.5), 1]), max(np.float64(3), 2), sorted(np.array([3, 1, 2])), sorted([np.float64(2.5), 1.0]), min([np.int64(3), np.int64(2)]))
b = np.array([1.0, 2.0, 3.0])
b2 = b
b2 += 1
print(b, b is b2, b.copy() is b, (b == b2).all(), np.sum(b == 2), bool((b > 0).all()), any(b > 3), all(b > 1), 5 if b.any() else 6, not b.any())
b[0], b[1] = b[1], b[0]
print(b, b.tolist(), b.astype(np.int64).tolist(), len(b.shape), [v for v in b if v > 2], {float(v): i for i, v in enumerate(b)})
for i, row in enumerate(np.eye(2)):
    for j, v in enumerate(row):
        print(i, j, v, end="; ")
print()
for p, q in zip(np.array([1, 2]), np.array([[1, 2], [3, 4]])):
    print(p, q, p * q)
def norm(v: np.ndarray) -> np.float64:
    return np.sqrt((v ** 2).sum())
def mean_of(values: list[float]) -> float:
    return float(np.mean(values))
class Layer:
    def __init__(self, n: int, m: int):
        self.w = np.ones((n, m)) * 0.5
        self.b = np.zeros(m)
    def forward(self, x):
        return x @ self.w + self.b
    def step(self, grad, lr=0.1):
        self.w -= lr * grad
        self.b[0] += 1
layer = Layer(2, 3)
layer.step(np.ones((2, 3)))
print(norm(b), mean_of([1, 2, 4]), layer.forward(np.array([1.0, 2.0])), layer.w, 0 < b[0] < 5, (b[0] < 5) == True)
print(isinstance(b, np.ndarray), isinstance(b[0], float), isinstance(b[0], np.floating), isinstance(np.int32(1), np.integer), isinstance(3, np.integer), type(b).__name__, b.dtype.name, np.issubdtype(b.dtype, np.floating))
