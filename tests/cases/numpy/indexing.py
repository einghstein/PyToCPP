"""Slices, lists, masks, None and ... as indexes, views, and the errors."""
import numpy as np

a = np.arange(24).reshape(2, 3, 4)
print(a[1], a[1, 2], a[1, 2, 3], a[:, 1], a[..., 1], a[0, ::-1, ::2], a[-1, -1, -1])
print(a[:, [0, 2]], a[:, [0, 2], 1], a[[0, 1], [1, 2]], a[0, [True, False, True]])
print(a[a % 5 == 0], a[:, np.array([1, 1, 0]), 1:3].shape, a[[0, 1], :, [2, 3]].shape)
b = a[0]
b[0, 0] = 100
print(a[0, 0, 0])
b[:, 1] = [7, 8, 9]
b[b > 9] = 0
b[[0, 2], [0, 0]] += 50
print(b)
c = np.arange(6)
c[1:] = c[:-1]
print(c)
c += 5
c *= 2
c -= np.arange(6)
print(c, c[c > 12].size)
d = c.astype(float)
d /= 4
d **= 2
print(d)
c[2:4] *= 10
c[0] += 1
print(c)
c[:] = 3
print(c, len(a), len(c))
m = np.zeros((3, 3), dtype=int)
m[np.arange(3), np.arange(3)] = [1, 2, 3]
m[1] = 9
m[:, 0] = np.array([4, 5, 6])
print(m, m.T, m.diagonal(), m.trace())
print(np.newaxis is None, c[:, np.newaxis].shape, c[None].shape, a.reshape(-1, 4).shape, a.reshape((4, -1)).shape)
for x in (lambda: c[10], lambda: a[0, 5], lambda: a[0, 0, 0, 0], lambda: c + np.arange(3), lambda: a.reshape(5, 5), lambda: c[1.5],
          lambda: np.array([[1, 2], [3]]), lambda: a @ c, lambda: np.array([]).max(), lambda: np.uint8(300), lambda: bool(c)):
    try:
        x()
        print("no error")
    except (IndexError, ValueError, OverflowError, TypeError) as e:
        print(type(e).__name__, e)
f = np.arange(3)
try:
    f += 0.5
except TypeError as e:
    print(e)
e1 = np.arange(10)
print(e1[2:8:2], e1[::-1], e1[-3:], e1[8:2], e1[slice(1, 4)])
print(3 in e1, 30 in e1, e1.tolist(), e1.item(3), [int(v) for v in e1 if v % 2], sum(e1), max(e1), min(e1), sorted(e1, reverse=True)[:2], list(e1[:3]))
print(e1.reshape(2, 5).tolist(), np.array([1.5]).item(), [x * 2 for x in np.array([1.5, 2.5])])
s, t = np.array([1, 2])
print(s, t, s + t, {int(s): "x"}, abs(np.array([-1, 2])), round(np.float64(2.567), 1), divmod(7, 2))
