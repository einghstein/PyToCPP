"""// and % of whole-number arrays by one number: every type, the largest and smallest numbers, random ones."""
import numpy as np

rng = np.random.default_rng(5)
total = 0
for name in ("int8", "int16", "int32", "int64", "uint8", "uint16", "uint32"):
    info = np.iinfo(name)
    low, high = int(info.min), int(info.max)
    edges = [low, low + 1, low // 2, low // 2 - 1 if low else 0, 0, 1, 2, 3, 6, 7, 8, 9, high // 2, high // 2 + 1, high - 1, high]
    if low:
        edges += [-1, -2, -3, -6, -7, -8, -9]
    values = np.array(edges, dtype=name)
    many = np.concatenate([values, rng.integers(low, high, size=60, dtype=name, endpoint=True)])
    divisors = [1, 2, 3, 5, 7, 8, 10, 16, 100, 127, high, high - 1, high // 2, high // 2 + 1, high // 3]
    divisors += [int(d) for d in rng.integers(1, high, size=12, dtype=name)]
    if low:
        divisors += [-1, -2, -3, -7, low, low + 1]
    for d in divisors:
        q, r = many // d, many % d
        plain = many.tolist() if d != -1 else []
        bad = [i for i, x in enumerate(plain) if int(q[i]) != x // d or int(r[i]) != x % d]
        total += len(bad)
        print(name, d, q.dtype, q[:5], r[:5], int(np.bitwise_xor.reduce(q)), int(np.bitwise_xor.reduce(r)), bad)
print("wrong:", total)
grid = np.arange(-20, 20).reshape(5, 8)
print(grid // 7, grid % 7, grid[:, ::2] // 3, grid.T % 5, divmod(grid[0], 4))
grid //= 3
grid %= 4
print(grid, np.arange(10) // 3, np.arange(3) // 0, np.arange(20) % 0)
bits = np.array([[1, 2, 3], [4, 5, 7]], dtype=np.uint8)
print(repr(np.bitwise_xor.reduce(bits)), np.bitwise_or.reduce(bits, axis=1), repr(np.bitwise_and.reduce(bits[0])), np.bitwise_xor.reduce(bits, axis=None))
print(repr(np.bitwise_and.reduce(np.array([], dtype=int))), repr(np.bitwise_xor.reduce([True, False, True])), np.logical_and.reduce([[True, True], [True, False]]))
