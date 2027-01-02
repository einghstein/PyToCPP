"""Lists that reach NumPy as values of unknown type, and results that were wrong."""
from typing import Any

import numpy as np


def box(x: Any) -> Any:
    return x


def show(name: str, f: Any) -> None:
    try:
        print(name, f())
    except (TypeError, ValueError) as e:
        print(name, type(e).__name__, e)


kept = [1, 2, 3]
rows = [[1, 2], [3, 4]]
a, b = box(kept), box(rows)
print(np.array(a), np.array(b), np.array(a).dtype, np.sum(a), np.array(kept) + a, kept, rows)
print(np.array(box([(1, 2), (3, 4)])).shape, np.array(box([1.5, 2])), np.maximum(a, 2))
for bins in ([3, 2, 1], [1, 2, 3]):
    for right in (False, True):
        print(bins, right, np.digitize([0.5, 1, 1.5, 2, 3, 4], bins, right=right))
show("pad", lambda: np.pad(np.zeros(0), 1, mode="edge"))
show("pad none", lambda: np.pad(np.zeros(0), 0, mode="edge"))
show("pad 2", lambda: np.pad(np.zeros((2, 0)), ((1, 1), (0, 0)), mode="edge").shape)
show("block", lambda: np.block([[1, 2], [3, 4]]))
show("block 1", lambda: np.block([[1, 2], 3]))
show("block 2", lambda: np.block([1, [2]]))
show("block 3", lambda: np.block([[1], [2, [3]]]))
show("block 4", lambda: np.block([[1, 2], []]))
show("block 5", lambda: np.block([]))
show("block 6", lambda: np.block([[1, 2], (3, 4)]))
ints = np.array([1, 2])
show("sqrt", lambda: np.sqrt(np.array([1.5, 2.0]), out=ints))
np.add.at(ints, [0], 1.5)
small = np.array([1, 2], dtype=np.uint8)
np.multiply.at(small, [0], -1)
np.divide.at(ints, [1, 1], [1.5, 1.0])
print(ints, small)
try:
    ints += np.array([1.5, 2.0])
except TypeError as e:
    print(type(e).__name__, type(e).__module__, e)
print(ints)

print(np.block([[np.eye(2), np.zeros((2, 1))], [np.ones((1, 2)), 5]]))
np.random.seed(5)
print(np.random.randint(0, [1, 5, 10]), np.random.randint(2, np.array([3, 9])), np.random.randint(0, [5, 9], size=(2, 2)).shape)
print(np.random.rand())
stack = np.array([[[2.0, 1.0], [1.0, 3.0]], [[4.0, 0.0], [1.0, 0.5]], [[0.0, 1.0], [1.0, 0.0]]])
print(np.round(np.linalg.inv(stack), 6), np.round(np.linalg.det(stack), 6))
print(np.linalg.inv(np.stack([stack, 2 * stack])).shape, np.linalg.det(stack.reshape(3, 1, 2, 2)).shape)
show("square", lambda: np.linalg.inv(np.ones((2, 2, 3))))
show("singular", lambda: np.linalg.inv(np.zeros((2, 2, 2))))
