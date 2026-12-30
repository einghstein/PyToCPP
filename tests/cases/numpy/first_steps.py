"""The basics: making arrays, operators, slices, reductions."""
import numpy as np

a = np.array([1, 2, 3])
b = np.arange(12).reshape(3, 4)
print(a, a.shape, a.dtype, a.ndim, a.size)
print(repr(a * 2), a + 0.5, a / 2, a // 2, a % 2, a ** 2, -a)
print(b)
print(repr(b[1:, ::2]), b[0], b[-1, 2], b[:, 1])
print(b.sum(), b.sum(axis=0), b.mean(axis=1), b.max(), b.T.shape)
print(repr(a[0]), repr(b.mean()), a.dtype == np.int64, repr(a.dtype))
c = np.zeros((2, 3))
c[0, 1] = 5
c[1] = [1, 2, 3]
c[:, 2] += 1.5
print(c)
mask = a > 1
print(mask, a[mask], (a > 1) & (a < 3), ~mask)
if a[0] < 5 and a.any():
    print("small", float(a[1]), int(a[2]), a[1] + 1)
for row in b:
    print(row, row.sum())
print(np.sqrt(a), np.linspace(0, 1, 5), np.dot(a, a), a @ a, b @ b.T)
x = 0.0
for v in a:
    x += v * 0.5
print(x, isinstance(a, np.ndarray), isinstance(a[0], np.ndarray), isinstance(a[0], np.integer))
print(b[..., None].shape, np.where(b > 5, b, 0), np.pi)
