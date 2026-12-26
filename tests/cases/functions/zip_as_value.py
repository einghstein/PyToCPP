"""zip and itertools.product passed around, compared, and used as dictionary keys."""
from itertools import product
from operator import mul
from typing import Any, Callable


class Wheel:
    def __init__(self, left: list, right: list, op: Any = None) -> None:
        self.left, self.right, self.op = left, right, op

    def __iter__(self):
        if self.op is None:
            yield from self.left
        else:
            for a, b in self.op(self.left, self.right):
                yield (a, b)

    def __len__(self) -> int:
        sizes: dict[Callable, Callable[[int, int], int]] = {zip: min, product: mul}
        return len(self.left) if self.op is None else sizes[self.op](len(self.left), len(self.right))

    def sign(self) -> str:
        return {zip: "+", product: "*"}.get(self.op, "?")


def go(op: Any, *rows: Any) -> list:
    return list(op(*rows))


for wheel in (Wheel([1, 2], [3, 4, 5], zip), Wheel([1, 2], ["a", "b"], product), Wheel([1], [])):
    print(list(wheel), len(wheel), wheel.sign())
print(go(zip, [1, 2], "ab", (True, None)), go(zip), go(zip, "xy"))
print(go(product, [1, 2], "ab"), go(product), go(product, [], [1]))
print(zip == zip, zip == product, len({zip, product, zip}))
import math

names: dict[Any, str] = {math.sin: "sine", math.gcd: "divisor", len: "length", sorted: "order"}
print([names.get(f, "?") for f in (math.gcd, math.cos, len, math.sin, sorted)], math.sin == math.sin, math.sin == math.cos)
