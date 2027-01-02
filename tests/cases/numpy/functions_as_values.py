import numpy as np

a = np.array([[3.0, 1.0, 2.0], [6.0, 5.0, 4.0]])
f = np.mean
print(f(a), f(a, axis=0), f(a, 1), f(a, axis=1, keepdims=True))


def reduce(f, a, **options):
    return f(a, **options)


def along(f, a):
    return f(a, axis=0)


for g in (np.sum, np.max, np.std, np.median, np.argmin, np.cumsum):
    print(along(g, a), reduce(g, a), reduce(g, a, axis=1))
named = {"sum": np.sum, "percentile": np.percentile, "sort": np.sort}
print(named["sum"](a, axis=0), named["percentile"](a, 50, axis=0), named["sort"](a, axis=0))
print(reduce(np.std, a, ddof=1))
out = np.zeros(3)
add = np.add
print(add(a[0], a[1]), add(a[0], a[1], out=out), out)
make = np.arange
print(make(5), make(1, 5), make(5, dtype=float), make(0, 10, 3), make(0, step=2, stop=7))
unique = np.unique
print(unique([3, 1, 3]), unique([3, 1, 3], return_counts=True), unique([3, 1, 3], return_inverse=True))
where = np.where
print(where(a > 3), where(a > 3, a, 0))
count = np.count_nonzero
print(count(a > 1), count(a > 1, axis=0), count(a > 1, axis=None))
line = np.linspace
print(line(0, 1), line(0, 1, 5), line(0, 1, num=3, endpoint=False))
zeros = np.zeros
print(zeros(2), zeros((2, 2), dtype=int), zeros(shape=3))
norm = np.linalg.norm
print(norm(a), norm(a, axis=1), norm(a, ord=1))
for bad in (lambda: f(a, foo=0), lambda: f(), lambda: f(a, axis=5)):
    try:
        bad()
    except (TypeError, ValueError) as e:
        print(type(e).__name__, e)
print(f.__name__, list(map(np.mean, [a, a + 1])), max([a[0], a[1]], key=np.sum))
fill = np.fill_diagonal
b = np.zeros((2, 2))
print(fill(b, val=3), b)
