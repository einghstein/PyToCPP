"""A program of several modules that all use numpy: planets, solvers, a histogram."""
import sys

import numpy as np

from lab import Body, System, jacobi, power_iteration
from lab.solve import DidNotConverge


def histogram(values, bins=5):
    counts, edges = np.histogram(values, bins=bins)
    for n, left, right in zip(counts, edges[:-1], edges[1:]):
        print(f"{left:8.3f} .. {right:8.3f} | {'#' * int(n)}")


def main() -> int:
    sun = Body("sun", 10.0, np.zeros(2), np.zeros(2))
    planets = [Body(f"p{i}", 0.01 * i, np.array([float(i), 0.0]), np.array([0.0, np.sqrt(10.0 / i)])) for i in range(1, 4)]
    system = System([sun] + planets)
    before = system.energy
    for _ in range(200):
        system.step(0.005)
    print(system.x.round(6), round(system.time, 6))
    print(f"energy drift: {abs(system.energy - before) / abs(before):.2e}"[:18], system.v.shape)
    print(sum(b.momentum() for b in system.bodies))
    a = np.array([[10.0, -1, 2], [-1, 11, -1], [2, -1, 10]])
    x, n = jacobi(a, np.array([6.0, 25, -11]))
    print(x.round(8), n, np.allclose(a @ x, [6, 25, -11]))
    try:
        jacobi([[1, 5], [7, 1]], np.array([1.0, 2.0]), most=20)
    except DidNotConverge as e:
        print("jacobi:", e)
    value, vector = power_iteration(a)
    print(round(value, 6), np.abs(vector).round(6), type(value).__name__)
    rng = np.random.default_rng(42)
    histogram(rng.normal(size=40))
    letters = np.array([ord(c) - 97 for c in "thequickbrownfoxjumpsoverthelazydog"])
    counts = np.bincount(letters, minlength=26)
    print("".join(chr(97 + i) for i in np.argsort(-counts, kind="stable")[:5]), counts.max(), counts.argmax())
    return 0


if __name__ == "__main__":
    sys.exit(main())
