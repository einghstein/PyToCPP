a, b = 1, 2
a, b = b, a
print(a, b)
x, y, z = "abc"
print(x, y, z)
first, *rest = [1, 2, 3, 4]
print(first, rest)
*init, last = (1, 2, 3)
print(init, last)
head, *middle, tail = range(6)
print(head, middle, tail)
only, *nothing = [5]
print(only, nothing)
(p, q), r = (1, 2), 3
print(p, q, r)
[m, [n, o]] = [1, [2, 3]]
print(m, n, o)
for i, (name, (lo, hi)) in enumerate([("a", (1, 2)), ("b", (3, 4))]):
    print(i, name, lo, hi)
xs = [0, 1, 2]
i = 0
i, xs[i] = 2, 9
print(i, xs)
xs[0], xs[1], xs[2] = xs[2], xs[0], xs[1]
print(xs)
c = d = []
c.append(1)
print(d, c is d)
fib_a, fib_b = 0, 1
seq = []
for _ in range(10):
    seq.append(fib_a)
    fib_a, fib_b = fib_b, fib_a + fib_b
print(seq)
print([*range(3), *"ab", *[7]], (*xs, 5), {**{"a": 1}, "b": 2, **{"a": 3}}, len({*xs, 9}))


def minmax(values):
    return min(values), max(values)


lo, hi = minmax([3, 1, 4, 1, 5])
print(lo, hi, minmax("hello"))
try:
    u, v = [1, 2, 3]
except ValueError as e:
    print("ValueError:", e)
try:
    u, v, w = [1, 2]
except ValueError as e:
    print("ValueError:", e)
