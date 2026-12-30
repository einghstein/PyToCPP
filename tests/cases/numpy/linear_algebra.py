"""numpy.linalg."""
import numpy as np
from numpy.linalg import norm, LinAlgError
from numpy import array, float64

a = np.array([[2.0, 1.0], [1.0, 3.0]])
print(np.linalg.det(a).round(10), np.linalg.inv(a).round(10), np.linalg.solve(a, [3, 5]).round(10), norm([3, 4]), norm(a), np.linalg.norm(a, axis=0), np.linalg.norm([1, -2, 3], 1), np.linalg.norm([1, -2, 3], np.inf))
print(np.linalg.matrix_power(np.array([[1, 1], [1, 0]]), 10), np.linalg.cholesky(a).round(10), np.linalg.matrix_power(a, 0), np.linalg.matrix_power(a, -1).round(10))
try:
    np.linalg.inv(np.zeros((2, 2)))
except np.linalg.LinAlgError as e:
    print(type(e).__name__, e)
try:
    np.linalg.det(np.zeros((2, 3)))
except LinAlgError as e:
    print(e)
m = np.arange(1, 10).reshape(3, 3) + np.eye(3) * 2
print((np.linalg.inv(m) @ m).round(8) + 0.0, np.allclose(m @ np.linalg.solve(m, [1, 2, 3]), [1, 2, 3]))
print(array([1, 2], dtype=float64), float64(3))
