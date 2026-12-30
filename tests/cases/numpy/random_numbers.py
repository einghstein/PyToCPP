"""numpy.random: the same numbers as numpy for the same seed, old and new generators."""
import numpy as np

for seed in (0, 1, 42, 123456):
    np.random.seed(seed)
    print(np.random.rand(3), np.random.randn(5), np.random.randint(0, 10, 5), np.random.random())
    print(np.random.randint(100), np.random.uniform(-1, 1, (2, 2)), np.random.normal(5, 2, size=3), np.random.normal())
    print(np.random.choice(5, 3), np.random.choice([10, 20, 30]), np.random.choice(6, size=4, replace=False), np.random.permutation(6))
    print(np.random.choice([1.5, 2.5, 3.5], size=4, p=[0.1, 0.2, 0.7]), np.random.choice(8, 3, replace=False, p=np.full(8, 1 / 8)))
    a = np.arange(8)
    np.random.shuffle(a)
    m = np.arange(12).reshape(4, 3)
    np.random.shuffle(m)
    names = ["a", "b", "c", "d"]
    np.random.shuffle(names)
    print(a, m, names, np.random.randint(0, 256, 6, dtype=np.uint8), np.random.randint(0, 100, 5, dtype=np.uint8), np.random.randint(0, 2**40, 2))
    print(np.random.exponential(2.0, 3), np.random.rand(2, 2), np.random.permutation([3, 1, 2]), np.random.random((2, 1)), np.random.randint(-5, 5, (2, 3)))
for seed in (0, 1, 42, 2**62 + 5, [1, 2, 3]):
    rng = np.random.default_rng(seed)
    print(rng.random(3), rng.integers(0, 10, 5), rng.integers(10), rng.random(), rng.normal(size=4), rng.standard_normal(2), rng.normal(10, 0.5))
    print(rng.uniform(2, 3, 2), rng.choice(5), rng.choice([1, 2, 3], 5), rng.choice(10, 4, replace=False), rng.permutation(5), rng.integers(1, 6, endpoint=True, size=8))
    print(rng.choice([1.5, 2.5], p=[0.3, 0.7], size=3), rng.integers(0, 2**40, 2), rng.integers(0, 50, 6, dtype=np.uint8), rng.integers(0, 50, 6, dtype=np.int32))
    b = np.arange(6)
    rng.shuffle(b)
    lst = [1, 2, 3, 4, 5]
    rng.shuffle(lst)
    print(b, lst, rng.permutation(np.arange(6).reshape(3, 2)), rng.choice(20000, 1000, replace=False).sum(), rng.choice([[1, 2], [3, 4]]))
rng = np.random.default_rng(7)
x = rng.normal(size=200000)
print(x.sum(), x.min(), x.max(), x.std(), rng.random())
s = np.random.RandomState(3)
print(s.rand(2), s.randint(5), s.randn(2, 2), s.permutation(4))
for f in (lambda: np.random.choice(3, 5, replace=False), lambda: rng.choice([1, 2], p=[0.5, 0.6]), lambda: np.random.randint(5, 5), lambda: np.random.seed(-1), lambda: rng.integers(0, 300, 3, dtype=np.uint8), lambda: rng.normal(0, -1)):
    try:
        f()
    except ValueError as e:
        print(e)
