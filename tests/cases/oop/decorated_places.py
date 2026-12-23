import functools
from contextlib import contextmanager


def shout(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        return str(f(*args, **kwargs)).upper()
    return wrapper


def announce(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        print("enter", f.__name__, len(args), sorted(kwargs))
        return f(*args, **kwargs)
    return wrapper


def as_list(f):
    @functools.wraps(f)
    def wrapper(self, *args):
        return list(f(self, *args))
    return wrapper


def same(f):
    print("registering", f.__name__)
    return f


class Machine:
    speed = 3

    @announce
    def __init__(self, name, level=1, *parts, **options):
        self.name = name
        self.level = level
        self.parts = parts
        self.options = options
        self._temp = 20

    @property
    @shout
    def title(self):
        return f"{self.name}-{self.level}"

    @property
    def temp(self):
        return self._temp

    @temp.setter
    @announce
    def temp(self, value):
        self._temp = value

    @as_list
    def countdown(self, start):
        while start > 0:
            yield start
            start -= 1

    @announce
    def _hidden(self):
        return "hidden"

    @announce
    def __secret(self, x):
        return x * 2

    def reveal(self):
        return self._hidden(), self.__secret(4)

    @announce
    def __call__(self, a, b=5):
        return a * b

    @announce
    def __eq__(self, other):
        return self.name == other.name

    def __hash__(self):
        return hash(self.name)

    @shout
    def __str__(self):
        return f"machine {self.name}"

    @announce
    def __len__(self):
        return len(self.parts)

    @same
    def plain(self, x: int = 4) -> int:
        """Doubles x."""
        return x * 2

    @functools.lru_cache(maxsize=None)
    def heavy(self, n):
        print("computing", n)
        return n ** 3

    @announce
    def update(self, **changes):
        for key, value in changes.items():
            print(" ", key, value)
        return len(changes)


m = Machine("press", 2, "bolt", "nut", colour="red")
print(m.name, m.level, m.parts, m.options)
print(m.title, m.countdown(3), m.reveal())
m.temp = 35
m.temp += 1
print(m.temp, m(2), m(2, b=3), str(m), len(m), m == Machine("press"))
print(m.plain() + 1, m.plain(x=10), m.heavy(3), m.heavy(3))
print(m.update(a=1, b="two"), m.update())
callback = m.plain
later = m.countdown
print(callback(6), later(2), [f(1) for f in (m.plain, m.countdown)])
unbound = Machine.plain
print(unbound(m, 9), getattr(m, "plain")(x=3))
