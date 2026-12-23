from typing import Iterator


def countdown(n: int) -> Iterator[int]:
    print("start")
    while n > 0:
        yield n
        n -= 1
    print("done")


gen = countdown(3)
print("created")
print(next(gen))
print(next(gen))
for v in gen:
    print("loop", v)
print(next(gen, -1))
try:
    next(gen)
except StopIteration:
    print("StopIteration")


def fib() -> Iterator[int]:
    a, b = 0, 1
    while True:
        yield a
        a, b = b, a + b


for i, f in enumerate(fib()):
    if i == 15:
        break
    print(i, f)


def chain(*groups: list[int]) -> Iterator[int]:
    for g in groups:
        yield from g


print(list(chain([1, 2], [], [3])))


def walk(tree: list) -> Iterator[int]:
    for node in tree:
        if isinstance(node, list):
            yield from walk(node)
        else:
            yield node


print(list(walk([1, [2, [3, 4], []], 5])))
print(sum(countdown(4)))
