"""pprint."""
from __future__ import annotations

import io
import pprint
from collections import Counter, OrderedDict, defaultdict, deque
from dataclasses import dataclass, field
from pprint import pformat, pp
from typing import Any

short = {"b": 1, "a": [1, 2]}
pprint.pprint(short)
pp(short)
data: dict[str, Any] = {
    "name": "a longer value that takes some space", "numbers": list(range(30)), "nested": {"x": (1,), "y": {"deep": [None, True]}},
    "text": "words " * 20, "bytes": b"0123456789" * 9, "set": {3, 1, 2}, "none": None,
}
pprint.pprint(data)
pprint.pprint(data, width=40, compact=True, depth=2)
print(pformat(data, indent=4, width=60, sort_dicts=False))
print(pformat([1234567, 89], underscore_numbers=True), pformat("one two " * 5, width=20))


@dataclass
class Item:
    name: str
    price: float
    tags: list[str] = field(default_factory=list)
    secret: int = field(default=0, repr=False)


items = [Item("lamp", 12.5, ["light", "table"]), Item("a chair with a long name", 99.0, ["wood"] * 6)]
pprint.pprint(items)
pprint.pprint({"counter": Counter("abracadabra" * 3), "queue": deque(range(25), maxlen=30), "ordered": OrderedDict(a=1)}, width=50)
groups: defaultdict[str, list[int]] = defaultdict(list)
for i in range(12):
    groups[f"group {i % 3}"].append(i * 1000)
print(pformat(groups, width=40))
mixed: list[Any] = [{1: "a", "x": 2, None: 3}, {20, 10}, frozenset(range(40, 60))]
pprint.pprint(mixed, width=30)
out = io.StringIO()
pprint.PrettyPrinter(width=30, stream=out).pprint(["first item", "second item", "third"])
print(repr(out.getvalue()))
loop: list[Any] = [1]
loop.append(loop)
print(pformat(loop).split("=")[0], pprint.saferepr({"b": 1, "a": 2}))
try:
    pprint.PrettyPrinter(depth=0)
except ValueError as e:
    print(e)
