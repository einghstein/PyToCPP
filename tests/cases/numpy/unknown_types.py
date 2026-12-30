"""Arrays where the translator does not know the type: in mixed lists, dicts, functions called with both."""
import numpy as np


def double(x):
    return x * 2


def total(items):
    t = 0
    for i in items:
        t += i
    return t


def norm2(v):
    return sum(x * x for x in v)


mixed = [1, 2.5, np.arange(3), np.float64(4), "text", [1, 2]]
for m in mixed:
    d = double(m)
    print(type(m).__name__, d, len(d) if hasattr(d, "__len__") else "-")
print(total([1, 2]), total([np.arange(2.0), np.ones(2)]), total(np.arange(4)), norm2([1, 2]), norm2(np.array([1.5, 2])))
box = {"a": np.zeros(2), "n": 3, "f": None}
box["a"][0] = 5
box["a"] += 1
box["n"] += 1
print(box, box["a"].sum(), box["a"].shape, box["a"].mean(axis=0))
for k, v in box.items():
    if isinstance(v, np.ndarray):
        print(k, v.dtype, v.tolist(), v[1:], v[::-1], v.reshape(2, 1), v.T, v.max(), (v > 1).any())
    elif v is None:
        print(k, "none")
    else:
        print(k, v + 1)
fs = [np.sin, np.cos, np.sqrt, abs, np.sum, lambda x: x ** 2]
for f in fs:
    print(np.round(f(np.array([0.0, 1.0, 4.0])), 6))
ops = {"mean": np.mean, "max": np.max, "std": np.std}
data = np.array([[1.0, 2], [3, 5]])
print({k: float(f(data)) for k, f in ops.items()})
def apply(f, *args, **kw):
    return f(*args, **kw)
print(apply(np.maximum, [1, 5], [3, 2]), apply(np.sum, data), apply(np.linspace, 0, 1).sum())
nested = [[np.int64(1), 2], [3, np.float64(4.5)]]
print(np.array(nested), sorted([np.float64(2), 1, np.int64(0)]), max(np.arange(3), key=lambda x: -x), np.float64(1) == 1, np.int64(3) in [1, 3], [1, 3].index(np.int64(3)))
pairs = list(zip(np.arange(3), np.arange(3) ** 2))
print(pairs, dict(pairs), np.array(pairs).sum(axis=0))
class Stack:
    def __init__(self):
        self.items = []
    def push(self, x):
        self.items.append(x)
        return self
    def peek(self):
        return self.items[-1]
s = Stack().push(np.eye(2)).push(3)
print(s.peek(), s.items[0] @ [1, 2], s.items[0][0], s.items[0][0, 0], s.items[0][:, 1])
s.items[0][0, 1] = 9
s.items[0][1] *= 4
print(s.items[0], -s.items[0], s.items[0] == 9, 1 - s.items[0], not s.items[0].all())
for x in (np.float64(1), np.int64(1), np.zeros(2), np.bool_(True)):
    print([n for n in ("shape", "mean", "sum", "__len__", "__iter__", "__setitem__", "is_integer", "real", "nothing", "partition", "dot", "tolist", "__index__") if hasattr(x, n)])
