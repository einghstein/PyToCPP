"""dot and inner with many axes, square and reciprocal of whole numbers, argsort of one number."""
import numpy as np


def show(f):
    try:
        r = f()
        print(repr(r), r.shape)
    except (ValueError, TypeError) as e:
        print(type(e).__name__, e)


a = np.arange(24).reshape(2, 3, 4)
b = np.arange(40).reshape(2, 4, 5)
print(np.dot(a, b), np.dot(a, b).shape, np.dot(a, np.arange(4)), np.dot(np.arange(4.0), b), np.dot(np.ones((2, 3)), a.reshape(4, 3, 2)))
show(lambda: np.dot(np.ones((2, 3)), b))
show(lambda: np.dot(np.ones((2, 3)), np.ones((2, 3))))
show(lambda: np.inner(a, np.ones((2, 4), dtype=int)))
show(lambda: np.inner(np.arange(4), a))
show(lambda: np.inner(np.ones((2, 3)), np.ones((2, 4))))
show(lambda: np.inner(np.ones((2, 3)), np.ones(4)))
show(lambda: np.inner(np.ones(3), np.ones((2, 2, 4))))
show(lambda: np.inner(np.arange(3), np.arange(3)))
show(lambda: a.dot(b[0]))
for t in ("int8", "int32", "int64", "uint8", "uint32"):
    show(lambda: np.reciprocal(np.array([1, 2, 100], dtype=t)))
show(lambda: np.reciprocal(np.array([-1, -2, 1])))
show(lambda: np.reciprocal(np.array([True])))
show(lambda: np.reciprocal(np.float32(4)))
show(lambda: np.reciprocal(4))
show(lambda: np.square(np.array([True, False])))
show(lambda: np.square(np.int8(100)))
show(lambda: np.square(3.0))
show(lambda: np.argsort(np.array(3)))
show(lambda: np.argsort(5, axis=0))
show(lambda: np.array(3).argsort())
show(lambda: np.argsort(np.array(3), axis=1))
huge = np.array([np.nan, np.inf, -np.inf, -1.5, 1e19, 2e19, -1e19, 7.9])
for t in ("uint64", "int64", "uint32", "int32"):
    print(huge.astype(t))
