"""`is` and `==` between functions, classes and bound methods."""
from functools import partial


def one(n: int = 1) -> int:
    return n


def two() -> int:
    return 2


def three() -> int:
    return 3


f = two
print(f is two, f == two, f is not two, f is three, f == three, f in (two, three), f in [three])
for g in (one, two):
    print(g.__name__, g(), g is one, g == one, g is two)
table = {"a": two, "b": three}
for name, h in table.items():
    print(name, h is two, h is three, h is table["a"], h == table["b"])


def outer(k: int):
    def inner() -> int:
        return k
    return inner


x, y = outer(1), outer(1)
z = x
print(x is y, x is z, x == y, x == z, z in [y], z in [x, y])
square = lambda v: v * v
cube = lambda v: v ** 3
best = square
print(best is square, best is cube, best == square)


class A:
    def m(self) -> int:
        return 1


a, b = A(), A()
print(a.m == a.m, a.m == b.m, A is A, len({two, three, f}), {two: 1, three: 2}[f])
p = partial(one, 3)
q = p
print(p is q, p == q, p(), min(two, three, key=lambda fn: fn()) is two)
maybe = None
for g in (two, None, three):
    if g is None:
        print("none")
    elif g is two:
        maybe = g
print(maybe is two, maybe is None)
