"""Methods called on values of unknown type: every way to pass arguments, and every mistake."""
LIMIT = 7


class Dog:
    def __init__(self):
        self.log = []

    def plain(self, a, b):
        return ("dog", a, b)

    def default(self, a, b=2, c="x"):
        return ("dog", a, b, c)

    def only(self, a, *, key=5):
        return ("dog", a, key)

    def must(self, a, *, key):
        return ("dog", a, key)

    def rest(self, a, *more, **named):
        return ("dog", a, more, named)

    def computed(self, a, b=LIMIT * 2, c=(1, 2)):
        return ("dog", a, b, c)

    def shared(self, a, seen=[]):
        seen.append(a)
        return len(seen)

    def nothing(self):
        self.log.append(1)

    def replace(self, box):
        box[0] = None
        return self.log

    @staticmethod
    def still(a, b=3):
        return a + b

    @classmethod
    def made(cls, a=1):
        return (cls.__name__, a)

    def __call__(self, a, b=1):
        return a - b


class Cat(Dog):
    def plain(self, a, b=10):
        return ("cat", a, b)

    def default(self, a, b=None, c=1.5):
        return ("cat", a, b, c)


def attempt(f):
    try:
        return f()
    except TypeError as e:
        return "TypeError: " + str(e)


things = [Dog(), Cat(), 5]
for i in range(2):
    t = things[i]
    print(attempt(lambda: t.plain(1, 2)), attempt(lambda: t.plain(1)), attempt(lambda: t.plain()))
    print(attempt(lambda: t.plain(1, 2, 3)), attempt(lambda: t.plain(1, b=3)), attempt(lambda: t.plain(1, a=3)))
    print(attempt(lambda: t.plain(1, z=3)), attempt(lambda: t.plain(b=1, a=2)))
    print(attempt(lambda: t.default(1)), attempt(lambda: t.default("s", None)), attempt(lambda: t.default(1, 2, 3)))
    print(attempt(lambda: t.default(1, c=3)), attempt(lambda: t.default()), attempt(lambda: t.default(1, 2, 3, 4)))
    print(attempt(lambda: t.only(1)), attempt(lambda: t.only(1, 2)), attempt(lambda: t.only(1, key=2)), attempt(lambda: t.only()))
    print(attempt(lambda: t.must(1)), attempt(lambda: t.must(1, 2)), attempt(lambda: t.must(1, key=2)))
    print(attempt(lambda: t.rest(1)), attempt(lambda: t.rest(1, 2, 3, k=4)), attempt(lambda: t.rest()))
    print(attempt(lambda: t.computed(1)), attempt(lambda: t.computed(1, 2)), attempt(lambda: t.computed(c=1, a=0)))
    print(t.shared(1), t.shared(2), t.shared(3, []), t.shared(4))
    print(t.nothing(), t.nothing(), attempt(lambda: t.nothing(1)), t.log)
    print(attempt(lambda: t.still(1)), attempt(lambda: t.still(1, 2)), attempt(lambda: t.made()), attempt(lambda: t.made(4)))
    print(attempt(lambda: t(5)), attempt(lambda: t(5, 2)), attempt(lambda: t()), attempt(lambda: t(5, b=4)))
    f = t.default
    print(f(1), f(1, 2), attempt(lambda: f()), f(c=1, a=2))
box = [things[0]]
print(box[0].replace(box), box)
functions = [lambda a, b=2: (a, b), max, 3]
print(functions[0](1), functions[0](1, 5), attempt(lambda: functions[0]()), attempt(lambda: functions[0](1, 2, 3)), functions[1](4, 9))
