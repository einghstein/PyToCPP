"""In-place operators, assignment, random keys, reductions over random shapes."""
import numpy as np
# in-place operators, assignment, indexing with random keys, reductions over random shapes
rs = np.random.RandomState(3)
types = [np.bool_, np.int8, np.int64, np.uint8, np.uint32, np.float32, np.float64]
def attempt(name, f):
    try:
        print(name, repr(f()))
    except (IndexError, ValueError, TypeError, OverflowError) as e:
        print(name, "IndexError" if isinstance(e, IndexError) else "ValueError" if isinstance(e, ValueError) else "OverflowError" if isinstance(e, OverflowError) else "TypeError")
def iadd(a, b):
    a += b
    return a
def isub(a, b):
    a -= b
    return a
def imul(a, b):
    a *= b
    return a
def idiv(a, b):
    a /= b
    return a
def ifloor(a, b):
    a //= b
    return a
def ior(a, b):
    a |= b
    return a
for t in types:
    for u in types:
        a, b = rs.randint(0, 5, 4).astype(t), rs.randint(1, 4, 4).astype(u)
        for name, f in (("+=", iadd), ("-=", isub), ("*=", imul), ("/=", idiv), ("//=", ifloor), ("|=", ior)):
            attempt(f"{t.__name__} {name} {u.__name__}", lambda: f(a.copy(), b))
            attempt(f"{t.__name__} {name} 2", lambda: f(a.copy(), 2))
            attempt(f"{t.__name__} {name} 1.5", lambda: f(a.copy(), 1.5))
def put(a, k, v):
    a = a.copy()
    a[k] = v
    return a
base = np.arange(60).reshape(3, 4, 5)
keys = [0, -1, 3, slice(None), slice(1, None), slice(None, None, -1), slice(5, 1, -2), None, ..., [0, 1], [2, 0, 1], [True, False, True], [True, False, True, True], [[0, 1], [1, 2]], [], 1.5]
for i in range(260):
    n = int(rs.randint(1, 4))
    key = tuple(keys[int(j)] for j in rs.randint(0, len(keys), n))
    if sum(1 for k in key if k is ...) > 1:
        continue
    attempt(f"{i} {key}", lambda: base[key])
    attempt(f"{i} set", lambda: put(base, key, -1).sum())
    attempt(f"{i} set row", lambda: put(base, key, [100, 200, 300, 400, 500]).sum(axis=0))
for i in range(120):
    shape = tuple(int(v) for v in rs.randint(1, 4, int(rs.randint(1, 5))))
    a = rs.randint(-9, 10, shape)
    f = a / 4
    for axis in (None, 0, -1, 1, 2, (0, 1)):
        attempt(f"{shape} {axis}", lambda: (a.sum(axis), a.max(axis), f.mean(axis), f.prod(axis), (a > 0).any(axis), f.min(axis, keepdims=True), f.std(axis)))
    attempt(f"{shape} more", lambda: (a.argmax(-1), np.sort(f, 0), np.argsort(a.ravel()[:1]), np.cumsum(a, 0), np.unique(a), a.T, np.flip(a), np.roll(a, 1), np.transpose(a).ravel(), np.squeeze(a).shape, np.diff(a, axis=0), np.median(f, axis=0), np.repeat(a, 2, axis=-1)))
