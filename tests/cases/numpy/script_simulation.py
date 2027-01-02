import numpy as np

rng = np.random.default_rng(7)
steps = rng.choice([-1, 1], size=(5, 50))
walk = np.cumsum(steps, axis=1)
print(walk[:, -1], np.abs(walk).max(axis=1))
print((walk == 0).argmax(axis=1))
# waiting line
arr = np.cumsum(rng.exponential(2.0, size=20))
srv = rng.exponential(scale=1.5, size=20)
start = np.zeros(20); end = np.zeros(20)
for i in range(20):
    start[i] = max(arr[i], end[i - 1] if i else 0.0)
    end[i] = start[i] + srv[i]
print(np.round(end - arr, 4))
n = rng.poisson(3.5, size=10); print(n, n.dtype)
b = rng.binomial(10, 0.3, size=10); print(b)
print(rng.poisson(50, 4), rng.binomial(100, 0.4, 4), rng.geometric(0.2, 4))
g = rng.gamma(2.0, 1.5, 3); print(np.round(g, 6))
print(np.round(rng.beta(2, 5, 3), 6), np.round(rng.standard_t(5, 3), 6), np.round(rng.chisquare(3, 2), 6))
print(np.round(rng.lognormal(0, 0.5, 3), 6), np.round(rng.triangular(0, 1, 2, 2), 6))
print(np.round(rng.dirichlet([1, 2, 3]), 6), rng.multinomial(20, [0.2, 0.3, 0.5]))
print(rng.standard_exponential(2).round(5))
print(rng.integers([1, 10], [5, 100]), rng.integers(0, [3, 1000, 5]), rng.integers(5, size=(2, 2), dtype=np.int32))
print(np.round(rng.laplace(0, 1, 2), 5), np.round(rng.logistic(0, 1, 2), 5), np.round(rng.gumbel(0, 1, 2), 5), np.round(rng.weibull(1.5, 2), 5), np.round(rng.rayleigh(2, 2), 5), np.round(rng.pareto(3, 2), 5))
# life
g = rng.integers(0, 2, (8, 8))
for _ in range(5):
    nb = sum(np.roll(np.roll(g, i, 0), j, 1) for i in (-1, 0, 1) for j in (-1, 0, 1) if (i, j) != (0, 0))
    g = ((nb == 3) | ((g == 1) & (nb == 2))).astype(int)
print(g)
pos = rng.random((6, 2)); vel = np.zeros((6, 2)); m = rng.uniform(1, 2, 6)
for _ in range(10):
    d = pos[None, :, :] - pos[:, None, :]
    r2 = (d ** 2).sum(axis=-1) + 0.01
    acc = (d * (m[None, :, None] / r2[..., None] ** 1.5)).sum(axis=1)
    vel += 0.001 * acc; pos += 0.001 * vel
print(np.round(pos, 5), np.round(np.linalg.norm(vel, axis=1), 5))
P = np.array([[0.9, 0.1], [0.5, 0.5]])
print(np.linalg.matrix_power(P, 10).round(5))
np.random.seed(3); print(np.random.poisson(4, 5), np.random.binomial(5, .5, 5), np.round(np.random.gamma(2., 1., 2), 5), np.random.rand(2).round(4))
