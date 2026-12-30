"""Arrays in dataclasses, annotations, properties, dicts, closures, generators and exceptions."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Callable
import numpy as np
import numpy.typing as npt
from numpy.typing import NDArray

GRAVITY = np.array([0.0, -9.81])
Vector = np.ndarray


@dataclass
class Particle:
    position: np.ndarray
    velocity: NDArray[np.float64]
    mass: float = 1.0
    trail: list[np.ndarray] = field(default_factory=list)

    def step(self, dt: float) -> None:
        self.velocity = self.velocity + GRAVITY * dt
        self.position += self.velocity * dt
        self.trail.append(self.position.copy())

    @property
    def energy(self) -> float:
        return 0.5 * self.mass * float(self.velocity @ self.velocity)


class Matrix:
    def __init__(self, data: npt.ArrayLike) -> None:
        self.data = np.asarray(data, dtype=np.float64)

    def __matmul__(self, other: "Matrix") -> "Matrix":
        return Matrix(self.data @ other.data)

    def __mul__(self, k: float) -> "Matrix":
        return Matrix(self.data * k)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Matrix) and np.array_equal(self.data, other.data)

    def __getitem__(self, key):
        return self.data[key]

    def __repr__(self) -> str:
        return f"Matrix({self.data.tolist()})"

    def __len__(self):
        return len(self.data)


def gradient_descent(f: Callable[[np.ndarray], float], grad: Callable[[np.ndarray], np.ndarray], x0: np.ndarray, rate: float = 0.1, steps: int = 100, callback: Optional[Callable] = None) -> tuple[np.ndarray, float]:
    x = x0.astype(float)
    for i in range(steps):
        g = grad(x)
        if np.linalg.norm(g) < 1e-8:
            break
        x -= rate * g
        if callback is not None and i % 25 == 0:
            callback(i, x)
    return x, f(x)


def batches(data: np.ndarray, size: int):
    for start in range(0, len(data), size):
        yield data[start:start + size]


def normalize(v: Vector) -> Optional[Vector]:
    n = np.linalg.norm(v)
    if n == 0:
        return None
    return v / n


def describe(x) -> str:
    if isinstance(x, np.ndarray):
        return f"array{x.shape}"
    if isinstance(x, (np.integer, np.floating)):
        return f"numpy number {x}"
    if isinstance(x, (int, float)):
        return f"number {x}"
    if x is None:
        return "nothing"
    return type(x).__name__


p = Particle(np.array([0.0, 10.0]), np.array([1.0, 0.0]))
for _ in range(3):
    p.step(0.1)
print(p.position.round(4), round(p.energy, 6), len(p.trail), p.trail[0].round(4))
a, b = Matrix([[1, 2], [3, 4]]), Matrix(np.eye(2))
print(a @ b, a @ b == a, a == b, a * 2, a[0, 1], a[1], len(a), a != 3)
seen = []
x, value = gradient_descent(lambda v: float((v ** 2).sum()), lambda v: 2 * v, np.array([3, -4]), callback=lambda i, v: seen.append((i, v.round(3).tolist())))
print(x.round(6) + 0.0, round(value, 9), seen)
print([len(b) for b in batches(np.arange(10), 4)], [b.sum() for b in batches(np.arange(10), 4)])
print(normalize(np.array([3.0, 4.0])), normalize(np.zeros(2)), normalize(np.zeros(2)) is None)
print([describe(v) for v in (np.zeros((2, 3)), np.int64(3), np.float32(2.5), 7, 2.5, None, "text", [1])])
table = {"a": np.arange(3), "b": np.ones(2)}
table["c"] = table["a"] * 2
for name, arr in sorted(table.items()):
    print(name, arr, arr.dtype, sum(arr))
total = np.zeros(3)
for arr in [np.arange(3), np.arange(3) * 1.5]:
    total += arr
print(total, np.array([table["a"], table["c"]]).shape, list(map(np.sum, [table["a"], table["c"]])), max([np.arange(3).max(), 1]))
cache: dict[tuple[int, int], np.ndarray] = {}
def block(i: int, j: int) -> np.ndarray:
    if (i, j) not in cache:
        cache[i, j] = np.full((i, j), i * j)
    return cache[i, j]
print(block(1, 2), block(1, 2) is block(1, 2), len(cache))
try:
    a.data.reshape(3, 3)
except ValueError as e:
    print("ValueError:", e)
try:
    np.ones((2, 3)) @ np.ones((2, 3))
except ValueError as e:
    print("shapes")
else:
    print("none")
stack = [np.array([1, 2])]
while stack:
    v = stack.pop()
    if v.sum() < 20:
        stack.append(v * 2)
    else:
        print(v)
res = np.empty((0, 2))
for i in range(3):
    res = np.vstack([res, [i, i * i]])
print(res, res.shape)
m = max(((i, j) for i in range(2) for j in range(2)), key=lambda ij: a.data[ij])
print(m, a.data[m], [str(v) for v in a.data.ravel()], "%s %5.1f" % (a.data[0], a.data[0, 0]))
flag = np.any(a.data > 3) and not np.all(a.data > 3)
print(flag, bool(flag), (a.data > 2).tolist(), 2 in a.data, sorted(a.data.ravel(), key=lambda v: -v)[:2])
