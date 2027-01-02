"""Arguments by name on values of unknown type: every mixture, defaults, keyword-only, and each mistake."""


def shown(f):
    try:
        return f()
    except TypeError as e:
        return f"TypeError: {e}"


class A:
    def __init__(self, x=1):
        self.x = x

    def move(self, dx, dy=10, *, scale=1, name="a"):
        self.x += 1
        return (dx, dy, scale, name)

    def must(self, a, *, b, c=3):
        return [a, b, c]

    def made(self, items=None, *more, **named):
        return items, more, sorted(named.items())

    def typed(self, n: int = 2, f: float = 0.5, s: str = "s"):
        return n * 2, f / 2, s.upper()

    def nothing(self):
        self.x = 0

    @classmethod
    def build(cls, x=5, y=6):
        return cls(x * y).x

    @staticmethod
    def add(p, q=2):
        return p - q


class B:
    def move(self, dy=7, dx=8, name="b", scale=9):
        return dx, dy, scale, name

    def __call__(self, one, two=2):
        return one, two


def plain(a, b=2, *, c=3):
    return a, b, c


order = []


def value(x):
    order.append(x)
    return x


things = [A(), B(), 5, "text"]
a, b = things[0], things[1]
functions = {"plain": plain, "b": b, "lambda": lambda u, v=4: (u, v), "A": A, 3: 4}
for t in (a, b):
    print(t.move(dx=1), t.move(dx=1, dy=2), t.move(dy=2, dx=1), t.move(5, scale=2), t.move(5, name="n", scale=3), t.move(5, 6, name="n"), t.move(dx=None, dy=[1]))
print(a.move(name=value(1), dx=value(2), scale=value(3), dy=value(4)), order)
print(a.must(1, b=2), a.must(b=2, a=1), a.must(c=1, b=2, a=3), a.made(items=1), a.made(1, 2, k=3, j=4), a.made(named=1, items=2))
print(a.typed(n=3), a.typed(s="x", n=4), a.typed(f=3.0), a.typed(1, s="q"), a.build(y=2), a.build(x=1, y=1), a.add(q=5, p=1), a.nothing(), a.x)
print([shown(f) for f in (
    lambda: a.move(), lambda: a.move(dy=1), lambda: a.move(1, dx=2), lambda: a.move(1, zz=2), lambda: a.move(1, 2, 3, scale=1),
    lambda: a.must(1), lambda: a.must(b=1), lambda: a.must(c=1), lambda: a.must(1, 2, b=3), lambda: a.nothing(x=1),
    lambda: b.move(1, 2, 3, 4, dx=5), lambda: b.move(zz=1))])
f = functions["plain"]
print(f(a=1), f(1, c=5), f(c=1, b=2, a=3), functions["b"](two=1, one=0), functions["lambda"](v=1, u=2), functions["A"](x=9).x)
print([shown(g) for g in (lambda: f(b=1), lambda: f(1, a=2), lambda: f(1, d=2), lambda: functions["lambda"](w=1))])
options = {"dx": 3, "name": "from a dict"}
print(a.move(**options), b.move(**options), a.move(dy=1, **options))
print("text".upper(), things[3].split(sep="x"), things[3].split(sep="t", maxsplit=1))
