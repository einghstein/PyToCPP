"""`**mapping` for functions of the runtime that take any keyword."""
import functools
import types
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace


def show(*args, **kwargs):
    return args, sorted(kwargs.items())


options = {"a": 1, "b": "two"}
print(SimpleNamespace(**options))
print(SimpleNamespace(c=3.5, **options), types.SimpleNamespace(**{}, z=1))
mixed = {"x": 1, "y": [2]}
print(SimpleNamespace(**options, **mixed, last=None))
f = functools.partial(show, 1, **options)
print(f(), f(2, c=3), f(**mixed))
g = functools.partial(show, k=0, **mixed)
print(g(5))
with ThreadPoolExecutor(2) as pool:
    print(pool.submit(show, 7, **options).result(), pool.submit(show, d=4, **mixed).result())


def named(**place):
    return SimpleNamespace(**place, extra=len(place))


print(named(center=(1, 2), size=5), named())


def failing(what):
    try:
        print(SimpleNamespace(**what))
    except TypeError as e:
        print("TypeError", str(e).split(" must ")[-1])


failing({"ok": 1})
failing(5)
failing({1: 2})
try:
    SimpleNamespace(a=0, **options)
except TypeError as e:
    print("got multiple values for keyword argument 'a'" in str(e))
