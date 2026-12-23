import functools
import time


def log(f):
    @functools.wraps(f)
    def w(*args, **kwargs):
        print("call", f.__name__, args[1:], kwargs)
        result = f(*args, **kwargs)
        print("  ->", result)
        return result
    return w


def positive(f):
    def w(self, x):
        if x < 0:
            raise ValueError("negative")
        return f(self, x)
    return w


def retry(times):
    def deco(f):
        @functools.wraps(f)
        def w(*args, **kwargs):
            for attempt in range(times):
                try:
                    return f(*args, **kwargs)
                except ValueError as e:
                    print("attempt", attempt + 1, "failed:", e)
            return None
        return w
    return deco


COMMANDS = {}


def command(name):
    def deco(f):
        COMMANDS[name] = f.__name__
        return f
    return deco


class Account:
    def __init__(self, v):
        self.v = v
        self.tries = 0

    @log
    def total(self, x, y=2):
        return self.v + x + y

    @positive
    def deposit(self, x):
        self.v += x
        return self.v

    @retry(3)
    def flaky(self, limit):
        self.tries += 1
        if self.tries < limit:
            raise ValueError(f"try {self.tries}")
        return self.tries

    @command("show")
    def show(self):
        return f"Account({self.v})"

    @log
    @positive
    def both(self, x):
        return x * self.v

    @property
    @log
    def double(self):
        return self.v * 2

    @staticmethod
    @log
    def helper(a, b=1):
        return a - b

    @log
    def __add__(self, other):
        return Account(self.v + other.v)

    def __repr__(self):
        return f"<{self.v}>"


class Savings(Account):
    @log
    def total(self, x, y=2):
        return super().total(x, y=y) * 10

    def flaky(self, limit):
        return super().flaky(limit)


a = Account(1)
print(a.total(5), a.total(5, 6), a.total(y=1, x=2))
print(a.deposit(4) + 1)
try:
    a.deposit(-1)
except ValueError as e:
    print(e)
print(a.flaky(2), a.flaky(9))
print(a.show(), COMMANDS, a.both(3), a.double, Account.helper(5), a.helper(5, b=2))
print(a + Account(100))
b = Savings(2)
print(b.total(1) + 1, b.flaky(1))
for t in [a, b]:
    print(t.total(0, y=1))
