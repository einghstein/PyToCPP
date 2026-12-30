"""What has a shorter way in the runtime: single numbers, masks, results used once."""
import numpy as np

a = np.array([1.5, -2.0, 0.0, 4.25, np.nan, np.inf])
n = np.array([3, -7, 0, 9223372036854775807, 5])
s = np.array([1.5, 2], dtype=np.float32)
for x in (a[0], a[1], a[2], a[4], n[0], n[1], n[3], s[0], np.bool_(True)):
    for y in (a[3], a[5], n[1], 2, 0.5, -3, True, s[1], np.int8(5)):
        with np.errstate(all="ignore"):
            for name, f in (("+", lambda: x + y), ("-", lambda: x - y), ("*", lambda: x * y), ("/", lambda: x / y), ("<", lambda: x < y), ("<=", lambda: x <= y), ("==", lambda: x == y), ("!=", lambda: x != y), (">", lambda: x > y), (">=", lambda: x >= y), ("r-", lambda: y - x), ("r/", lambda: y / x)):
                try:
                    r = f()
                    print(repr(x), name, repr(y), repr(r), r.dtype, end="; ")
                except Exception as e:
                    print(repr(x), name, repr(y), type(e).__name__, end="; ")
        print()
total = a[0]
for v in a[:4]:
    total += v
    total *= 1.5
    total -= n[0]
print(repr(total), float(total), int(n[1]), float(a[1]), int(a[0]), bool(a[2]), bool(a[0] > 1))
big = np.arange(10000, dtype=float).reshape(100, 100)
other = big[::-1] * 0.5
r = (big + other) * 2 - big / (other + 1) + (1 - (big - other)) / 3
print(r.sum(), r[5, 5], big.sum(), other.sum())
def keep(x):
    global kept
    kept = x
    return x
r = keep(big + 1) * 2 + 1
print(kept.sum(), r.sum())
c = [big + 1]
r = c[0] * 3
print(c[0].sum(), r.sum())
r = (big + 1).T * 2
print(r[3, 4], ((big + 1)[1:] - 5).sum(), (big + s[0]).dtype, ((big + 1) * n[0]).dtype, ((big + 1).astype(np.float32) * a[0]).dtype)
r = 1.0 - (big * 2)
r2 = (big * 2) - (big * 3)
print(r[0, :3], r2[1, :3], ((big + 1) + big[0]).shape, (big[0] + (big[0] + 1)).sum(), ((big[:1] + 1) + big).sum())
m = big % 7 == 0
print(big[m].sum(), big[m].shape, big[~m][:4], big[m.T][:5], big.T[m][:5], big[::2, ::3][m[::2, ::3]][:5], big[big > 1e9])
w = big.copy()
w[m] = -1
w[w > 5000] = 0
w.T[m] += 0.5
w[::2][m[::2]] = 7
print(w.sum(), w[0, :9])
f = np.array([True, False, True])
f[f] = False
print(f)
g = np.arange(6).reshape(2, 3)
g[g > 2] = [10, 20, 30]
g[g == 1] = 2.9
print(g, g[np.array([True, False])], g[:, np.array([True, False, True])])
t = np.array([3, 1, np.nan, 2, 1, np.nan, -np.inf])
print(np.sort(t), np.argsort(t), np.argsort([2, 1, 2, 1, 0]), np.sort(np.array([[3, 1], [0, 2]]), axis=0), np.argsort(-t)[:3], np.sort(["b", "a"]) if False else "")
