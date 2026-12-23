import functools
import operator


@functools.lru_cache(maxsize=None)
def ways(n: int, k: int) -> int:
    if n == 0:
        return 1
    return sum(ways(n - step, k) for step in range(1, k + 1) if step <= n)


@functools.cache
def grid(r: int, c: int) -> int:
    print("  compute", r, c)
    return 1 if r == 0 or c == 0 else grid(r - 1, c) + grid(r, c - 1)


print(ways(30, 2), ways(20, 3))
print(grid(2, 2))
print(grid(2, 2), grid(1, 2))


def power(base: int, exp: int) -> int:
    return base ** exp


square = functools.partial(power, exp=2)
two_to = functools.partial(power, 2)
print(square(9), two_to(10), list(map(square, range(5))))
print(functools.reduce(operator.mul, range(1, 8)), functools.reduce(operator.add, [], 0))
print(functools.reduce(lambda a, b: a + [a[-1] + b], [1, 2, 3], [0]))


def by_rule(a: str, b: str) -> int:
    if len(a) != len(b):
        return len(b) - len(a)
    return -1 if a < b else 1 if a > b else 0


print(sorted(["b", "ccc", "aa", "a", "ddd"], key=functools.cmp_to_key(by_rule)))
