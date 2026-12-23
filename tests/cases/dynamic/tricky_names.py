# names that only look constant, and classes whose arguments clash
class P:
    def __init__(self):
        self.a = 1
        self.b = 2.5
        self.c = "x"
        self.d = [1]


def by_name(p):
    out = []
    for n in ("a", "b"):
        out.append(getattr(p, n))
        n = "c"
        out.append(getattr(p, n))
    return out


def last(p):
    for n in ("a", "d"):
        pass
    return getattr(p, n)


p = P()
print(by_name(p), last(p))
for n in ("a", "b"):
    for value in (1, "text", None):
        setattr(p, n, value)
        print(getattr(p, n), p.a, p.b)
for (n, v) in (("a", 3), ("d", {"k": 1})):
    setattr(p, n, v)
print(p.a, p.d, p.c)


class One:
    def __init__(self, x, y=2):
        self.v = (x, y)


class Two:
    def __init__(self, x, y, z=3):
        self.v = (x, y, z)


class Zero:
    def __init__(self):
        self.v = ()


def make(c, *a):
    try:
        return c(*a).v
    except TypeError as e:
        return str(e)


for group in ([One, Two], [One, Zero], [Two, Zero, One]):
    for c in group:
        print(c.__name__, make(c), make(c, 1), make(c, 1, 5), make(c, 1, 5, 7))
pair = {"one": One, "two": Two}
print(pair["one"](1, 2).v, pair["two"](1, 2).v)


def plain(x, y):
    return One(x + y)


mixed = [One, plain]
print([m(1, 4).v for m in mixed])


class HasGet:
    def __init__(self):
        self.get = lambda k: k * 2
        self.items = 5


things = [HasGet(), {"q": 1}]
for t in things:
    try:
        print(t.get("q"), end=" ")
        print(t.items())
    except TypeError as e:
        print(e)
