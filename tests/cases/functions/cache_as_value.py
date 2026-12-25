"""lru_cache and cache called as functions, on methods, functions and lambdas."""
import functools
from functools import cache, lru_cache


class Table:
    def __init__(self, base: int) -> None:
        self.base = base
        self.asked = 0
        self.value = lru_cache(maxsize=None)(self._value)
        self.few = lru_cache(maxsize=2)(self._value)

    def _value(self, x: int, y: int = 0) -> int:
        self.asked += 1
        return self.base * x + y


a, b = Table(10), Table(100)
print(a.value(1), a.value(1), b.value(1), a.value(1, 2), a.value(1, y=2), a.value(x=1), a.asked, b.asked)
print(a.value.cache_info(), b.value.cache_info())
a.value.cache_clear()
print(a.value(1), a.asked, a.value.cache_info().misses)
print([a.few(i) for i in (1, 2, 1, 3, 1, 2)], a.few.cache_info())

calls = []


def slow(x):
    calls.append(x)
    return f"<{x}>"


quick = functools.cache(slow)
print(quick(1), quick(1), quick(1.0), quick(True), quick("1"), quick((1, 2)), quick((1, 2)), calls)
print(quick.cache_info(), quick.__wrapped__(5), quick.__name__)
plain = lru_cache(slow)
print(plain(1), plain.cache_info())
strict = lru_cache(maxsize=10, typed=True)(slow)
print(strict(1), strict(1.0), strict(True), strict(1), strict.cache_info())
double = cache(lambda n: n * 2)
print(sum(double(i % 3) for i in range(10)), double.cache_info().hits)
off = lru_cache(maxsize=0)(slow)
print(off(1), off(1), off.cache_info())
for bad in ([1], {"a": 1}):
    try:
        quick(bad)
    except TypeError as e:
        print(e)
try:
    lru_cache("x")
except TypeError as e:
    print(e)
maker = lru_cache(5)
print(maker(slow)(7))


@lru_cache(maxsize=None)
def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


print(fib(80), fib.cache_info())
