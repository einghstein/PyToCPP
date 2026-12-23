from functools import reduce

square = lambda x: x * x
add = lambda a, b=1: a + b
print(square(7), add(2), add(2, 3), (lambda: "now")())
compose = lambda f, g: lambda x: f(g(x))
inc_then_square = compose(square, add)
print(inc_then_square(4), compose(add, square)(4))
points = [(2, 3), (1, -1), (0, 5), (1, 4)]
print(sorted(points, key=lambda p: p[0] * p[0] + p[1] * p[1]))
print(sorted(points, key=lambda p: (p[0], -p[1])))
print(max(points, key=lambda p: p[1]), min(points, key=lambda p: sum(p)))
print(reduce(lambda acc, p: acc + p[0] * p[1], points, 0))
print(reduce(lambda a, b: a + b, ["a", "b", "c"]))
print(list(map(lambda s: s.title(), ["ada lovelace", "alan turing"])))
classify = lambda n: "neg" if n < 0 else "zero" if n == 0 else "pos"
print([classify(n) for n in (-2, 0, 2)])
Y = lambda f: (lambda x: f(x, x))
print(Y(lambda a, b: a * 100 + b)(3))
print((lambda *a, **k: (a, k))(1, 2, z=3))
