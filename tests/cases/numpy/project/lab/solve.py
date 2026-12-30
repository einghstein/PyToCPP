import numpy as np


class DidNotConverge(Exception):
    pass


def jacobi(a, b, tolerance=1e-10, most=500):
    """Solve a x = b; gives x and the number of rounds."""
    a = np.asarray(a, dtype=float)
    d = np.diag(a)
    rest = a - np.diagflat(d)
    x = np.zeros_like(b, dtype=float)
    for n in range(1, most + 1):
        new = (b - rest @ x) / d
        if np.allclose(new, x, atol=tolerance, rtol=0):
            return new, n
        x = new
    raise DidNotConverge(f"no solution after {most} rounds")


def power_iteration(a, rounds=100, seed=0):
    rng = np.random.default_rng(seed)
    v = rng.random(a.shape[0])
    for _ in range(rounds):
        v = a @ v
        v /= np.linalg.norm(v)
    return v @ a @ v, v
