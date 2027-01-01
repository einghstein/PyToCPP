"""f(*g()): g runs once and before the other arguments, and the types stay known."""


class Point:
    def __init__(self, x, y, z=0.0):
        self.x = x
        self.y = y
        self.z = z

    def move(self, dx, dy):
        self.x += dx
        self.y += dy
        return self

    def __repr__(self):
        return f"Point({self.x}, {self.y}, {self.z})"


calls = []


def note(x):
    calls.append(x)
    return x


def turn(p):
    calls.append("turn")
    return -p.y, p.x


def show(a, b, c="-", *rest, key=None):
    print(a, b, c, rest, key)


def varying(n):
    return (1, 2) if n == 0 else (1, 2, 3)


def changing():
    return store[0]


store = [(1, 2)]


def pairs():
    for i in range(3):
        yield i, i * i


def none():
    return ()


p = Point(1.0, 2.0)
p = Point(*turn(p))
print(p, calls)
p.move(*turn(p)).move(*turn(p))
print(p, calls)
show(*turn(p), note("last"), key=note("key"))
show("first", *turn(p))
show(note("a"), *turn(p), note("b"))
show(*turn(p), *turn(p), key=1)
show(*(1, 2), *none(), 3)
print(calls)
print([Point(*turn(Point(i, i + 1))) for i in range(3)])
print([Point(*q) for q in pairs()], {k: Point(*turn(Point(k, 1))) for k in (1, 2)})
make = lambda q: Point(*turn(q))
print(make(p), make(make(p)))
calls.clear()
print(p.x > 100 and Point(*turn(p)), Point(*turn(p)) if p.x > 100 else "no", calls)
while Point(*turn(p)).x < 10 and len(calls) < 5:
    p.y -= 1
print(p, len(calls))
for n in range(2):
    show(*varying(n))
show(*changing())
store[0] = (3, 4)
show(*changing())
try:
    Point(*turn(p), 1, 2)
except TypeError as e:
    print(e)
try:
    show(*none())
except TypeError as e:
    print("TypeError")


def steps():
    got = yield 1
    q = Point(*got)
    yield Point(*turn(q))


s = steps()
next(s)
print(s.send((4, 5)))
print(max(*turn(p)), "{} {}".format(*turn(p)))
