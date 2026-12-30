"""Several hundred random arrays, printed."""
import numpy as np
# printing: many random values of every size
rs = np.random.RandomState(1)
for i in range(700):
    n = int(rs.randint(1, 6))
    low = int(rs.randint(-12, 12))
    a = (rs.rand(n) - 0.3) * 10.0 ** rs.randint(low, low + int(rs.randint(1, 8)), n)
    if i % 3 == 0:
        a = a.round(int(rs.randint(0, 5)))
    if i % 11 == 0:
        a[0] = [np.nan, np.inf, -np.inf][i % 3]
    f = a.astype(np.float32)
    print(repr(a), a, repr(f), f, repr(a[0]), a[0], repr(f[0]), f[0], a.tolist()[0], f"{a[-1]:.3f} {a[-1]:g} {f[-1]:.2e}")
for i in range(60):
    m = (rs.rand(int(rs.randint(1, 5)), int(rs.randint(1, 30))) * 10.0 ** rs.randint(-3, 9)).round(int(rs.randint(0, 4)))
    print(m, repr(m), (m * 3).astype(np.int64), repr((m * 3 - 50).astype(np.int32)), m > 5)
