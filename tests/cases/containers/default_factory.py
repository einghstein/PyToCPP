"""defaultdict.default_factory, and type(None) among the classes of isinstance()."""
from collections import defaultdict
from typing import Any


class Box:
    def __init__(self) -> None:
        self.items: list[int] = []

    def __repr__(self) -> str:
        return f"Box({self.items})"


def zero() -> int:
    return 0


d: defaultdict[str, list[int]] = defaultdict(list)
d["a"].append(1)
print(d, d.default_factory, repr(d.default_factory))
counts: defaultdict[str, int] = defaultdict(zero)
counts["x"] += 1
print(dict(counts), str(counts.default_factory).startswith("<function zero at"))
boxes: defaultdict[str, Box] = defaultdict(Box)
boxes["a"].items.append(3)
print(boxes, boxes.default_factory, str(zero)[:18], f"{zero}"[:14])
print(str(defaultdict(lambda: 5, {"n": 1}))[:35], str(defaultdict(zero, {1: 2}))[:27])
boxed: list[Any] = [d, defaultdict(None, {"k": 2}), defaultdict(int)]
print([x.default_factory for x in boxed], boxed[2].default_factory())


def kind(v: Any) -> str:
    if isinstance(v, (int, type(None))):
        return "int or None"
    return "None" if isinstance(v, type(None)) else "other"


print(kind(None), kind(1), kind("s"), isinstance(boxed[0], type(None)))
