import functools
import threading
import time


def synchronized(f):
    @functools.wraps(f)
    def wrapper(self, *args, **kwargs):
        with self.lock:
            return f(self, *args, **kwargs)
    return wrapper


def counted(f):
    count = 0

    def wrapper(*args, **kwargs):
        nonlocal count
        count += 1
        TOTALS[f.__name__] = count
        return f(*args, **kwargs)
    return wrapper


def memo(f):
    cache = {}

    @functools.wraps(f)
    def wrapper(self, n):
        if n not in cache:
            cache[n] = f(self, n)
        else:
            HITS.append(n)
        return cache[n]
    return wrapper


def timed(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = f(*args, **kwargs)
        TIMES[f.__qualname__] = time.perf_counter() - start >= 0
        return result
    return wrapper


def requires(role):
    def decorate(f):
        def wrapper(self, *args):
            if role not in self.roles:
                raise PermissionError(f"{f.__name__} needs {role}")
            return f(self, *args)
        return wrapper
    return decorate


TOTALS, HITS, TIMES = {}, [], {}
admin_only = requires("admin")


class Bank:
    def __init__(self, roles=()):
        self.lock = threading.RLock()
        self.balance = 0
        self.roles = set(roles)

    @synchronized
    def add(self, n):
        current = self.balance
        time.sleep(0)
        self.balance = current + n

    @synchronized
    @counted
    def add_twice(self, n):
        self.add(n)
        self.add(n)

    @memo
    def fib(self, n):
        return n if n < 2 else self.fib(n - 1) + self.fib(n - 2)

    @timed
    def work(self, items, factor=1):
        return sum(i * factor for i in items)

    @admin_only
    def reset(self):
        old, self.balance = self.balance, 0
        return old

    @requires("teller")
    def report(self, title, width):
        return title.center(width, "*") + str(self.balance)


bank = Bank(["admin"])
threads = [threading.Thread(target=lambda: [bank.add_twice(1) for _ in range(50)]) for _ in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print(bank.balance, TOTALS)
print(bank.fib(30), len(HITS), bank.fib(30), len(HITS))
print(bank.work([1, 2, 3]), bank.work(range(5), factor=2), bank.work(items=[4]), TIMES)
print(bank.reset(), bank.balance)
try:
    bank.report("sum", 9)
except PermissionError as e:
    print(e)
print(Bank(("teller",)).report("sum", 9))
