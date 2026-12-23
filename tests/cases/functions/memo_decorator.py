from typing import Callable

calls: int = 0


def memoize(func: Callable[[int], int]) -> Callable[[int], int]:
    cache: dict[int, int] = {}

    def wrapper(n: int) -> int:
        if n not in cache:
            cache[n] = func(n)
        return cache[n]
    return wrapper


@memoize
def fib(n: int) -> int:
    global calls
    calls += 1
    return n if n < 2 else fib(n - 1) + fib(n - 2)


def count_calls(func: Callable[..., int]) -> Callable[..., int]:
    count = 0

    def wrapper(*args: int) -> int:
        nonlocal count
        count += 1
        print(f"call #{count} with {args}")
        return func(*args)
    return wrapper


@count_calls
def add3(a: int, b: int, c: int = 0) -> int:
    return a + b + c


def apply_n(f: Callable[[int], int], n: int, x: int) -> int:
    for _ in range(n):
        x = f(x)
    return x


print(fib(30), calls)
print(fib(60), calls)
print(add3(1, 2))
print(add3(1, 2, 3))
print(apply_n(lambda v: v * 3, 5, 1))
print(apply_n(fib, 2, 8), calls)
