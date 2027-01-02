"""Attributes of functions: counters and caches."""


def fib(n):
    """Counts its calls."""
    fib.calls += 1
    if n in fib.cache:
        return fib.cache[n]
    fib.cache[n] = n if n < 2 else fib(n - 1) + fib(n - 2)
    return fib.cache[n]


fib.calls = 0
fib.cache = {}


def next_id(prefix="id"):
    next_id.last = next_id.last + 1
    return f"{prefix}{next_id.last}"


next_id.last: int = 0


def reset():
    def inner():
        next_id.last = 10
    inner()
    fib.cache.clear()


print(fib(30), fib.calls, len(fib.cache))
print(next_id(), next_id("x"), next_id.last)
reset()
print(next_id(), fib.calls, fib.cache)
print([fib.calls for _ in range(2)], fib.__name__)


class Counter:
    def hit(self):
        fib.calls -= 1
        return fib.calls


print(Counter().hit())
