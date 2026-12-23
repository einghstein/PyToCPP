"""`xs += ...` inside a function changes the caller's object: calls keep their order."""
from collections import deque


def grow(xs):
    xs += [1]
    return len(xs)


def grow_set(s: set[int]) -> int:
    s |= {len(s)}
    return len(s)


def grow_dict(d: dict[int, int]) -> int:
    d |= {len(d): 0}
    return len(d)


def grow_queue(q: deque[int]) -> int:
    q += [5]
    return len(q)


def grow_bytes(b: bytearray) -> int:
    b += b"x"
    return len(b)


def grow_any(x):
    x += [0]
    return len(x)


def fresh(n: int) -> list[int]:
    out: list[int] = []
    for i in range(n):
        out += [i]
    return out


xs, s, d, q, b = [0], {0}, {0: 0}, deque([0]), bytearray(b"a")
print(len(xs), grow(xs), len(xs))
print(len(s), grow_set(s), len(s), [len(s), grow_set(s), len(s)])
print(len(d), grow_dict(d), len(d))
print(len(q), grow_queue(q), len(q))
print(len(b), grow_bytes(b), len(b), (len(b), grow_bytes(b), len(b)))
things = [[1], ["a"], 5]
print(len(things[0]), grow_any(things[0]), len(things[0]))
print(fresh(2), fresh(3) + fresh(1))
print({k: v for k, v in (p.split("=") for p in "a=1&b=2".split("&"))}, [z for z in (y for y in "ab")])
