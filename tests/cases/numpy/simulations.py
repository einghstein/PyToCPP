"""Life, heat, primes, images, statistics, matrices: numpy as people use it."""
import numpy as np


def life(grid, steps):
    for _ in range(steps):
        n = sum(np.roll(np.roll(grid, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0))
        grid = ((n == 3) | ((grid == 1) & (n == 2))).astype(int)
    return grid


def heat(n, steps):
    u = np.zeros((n, n))
    u[0, :] = 100
    for _ in range(steps):
        u[1:-1, 1:-1] = 0.25 * (u[2:, 1:-1] + u[:-2, 1:-1] + u[1:-1, 2:] + u[1:-1, :-2])
    return u


def primes(n):
    sieve = np.ones(n + 1, dtype=bool)
    sieve[:2] = False
    for i in range(2, int(n ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = False
    return np.nonzero(sieve)[0]


def mandelbrot(w, h, limit):
    y, x = np.meshgrid(np.linspace(-1.2, 1.2, h), np.linspace(-2, 0.8, w), indexing="ij")
    zr, zi = np.zeros_like(x), np.zeros_like(x)
    count = np.zeros(x.shape, dtype=np.int32)
    for i in range(limit):
        inside = zr * zr + zi * zi <= 4
        count[inside] += 1
        zr, zi = np.where(inside, zr * zr - zi * zi + x, zr), np.where(inside, 2 * zr * zi + y, zi)
    return count


def blur(image, size=3):
    pad = size // 2
    padded = np.pad(image, pad, mode="edge")
    out = np.zeros(image.shape)
    for dy in range(size):
        for dx in range(size):
            out += padded[dy:dy + image.shape[0], dx:dx + image.shape[1]]
    return out / size ** 2


def moving_average(a, n):
    c = np.cumsum(np.insert(a, 0, 0))
    return (c[n:] - c[:-n]) / n


glider = np.zeros((8, 8), dtype=int)
glider[[0, 1, 2, 2, 2], [1, 2, 0, 1, 2]] = 1
for row in life(glider, 6):
    print("".join(".#"[c] for c in row))
print(np.round(heat(6, 40), 3))
p = primes(100)
print(p, len(p), p[p % 4 == 1], np.diff(p).max())
m = mandelbrot(40, 12, 30)
print("\n".join("".join(" .:-=+*#%@"[min(v // 3, 9)] for v in r) for r in m))
image = np.arange(30).reshape(5, 6) % 7
print(blur(image).round(3), moving_average(np.arange(8.0), 3))
data = np.array([[1.2, 3.4, 2.2], [0.5, 9.1, 4.4], [7.7, 2.1, 3.3]])
z = (data - data.mean(axis=0)) / data.std(axis=0)
print(z, (z.T @ z / len(z)).round(6))
order = np.argsort(-data[:, 1])
print(order, data[order], np.argmax(data, axis=0), data.max(axis=1, keepdims=True) - data)
board = np.full((3, 3), -1)
board[1, 1] = 0
board[0, :2] = 1
print(board, (board == 1).sum(), np.trace(board), np.all(board != -1), np.fliplr(board).diagonal())
counts, edges = np.histogram(data, bins=4, range=(0, 10))
for c, lo, hi in zip(counts, edges[:-1], edges[1:]):
    print(f"{lo:5.2f}-{hi:5.2f} {'#' * c} {c}")
