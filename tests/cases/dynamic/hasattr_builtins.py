"""hasattr() and getattr() on built-in values whose type is dynamic."""
from collections import Counter, OrderedDict, defaultdict, deque
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
import io
import re


class Own:
    limit = 3

    def __init__(self) -> None:
        self.size = 1

    def __len__(self) -> int:
        return self.size


NAMES = ["items", "append", "keys", "add", "upper", "read", "__len__", "__iter__", "__next__", "__call__", "__getitem__",
         "__contains__", "real", "bit_length", "is_integer", "copy", "count", "index", "pop", "most_common", "year", "hour",
         "days", "stem", "exists", "group", "search", "getvalue", "extendleft", "decode", "nothing", "size", "top", "limit",
         "__eq__", "__str__", "__hash__", "__class__", "x", "", "app"]
values: list[Any] = [None, True, 5, 2.5, "s", b"b", bytearray(b"b"), [1], (1,), {1}, frozenset({1}), {"a": 1}, range(2),
                     Counter("ab"), OrderedDict(), defaultdict(int), deque([1]), date(2024, 1, 2), datetime(2024, 1, 2),
                     timedelta(1), Path("a/b.c"), re.match("a", "a"), re.compile("a"), io.StringIO("t"), {}.keys(), {}.values(),
                     {}.items(), slice(1, 2), Own(), ValueError("v")]
for i, v in enumerate(values):
    print(i, " ".join(n for n in NAMES if hasattr(v, n)))
box: Any = [3, 1]
add = getattr(box, "append")
add(2)
getattr(box, "sort")()
print(box, getattr({"a": 1}, "get")("a"), getattr("x,y", "split")(","), getattr(box, "nothing", "default"))
table: Any = {"k": [1]}
print(list(getattr(table, "items")()), getattr(deque([1, 2]), "popleft")(), getattr({1, 2}, "union")([3]))
for name in ("nope", "items"):
    try:
        print(getattr(box, name))
    except AttributeError as e:
        print("AttributeError:", e)
try:
    box.items()
except AttributeError as e:
    print("AttributeError:", e)


def pairs(query: Any) -> list[Any]:
    if hasattr(query, "items"):
        return list(query.items())
    return list(query) if hasattr(query, "__len__") else [query]


print(pairs({"a": 1}), pairs([("a", 2)]), pairs(5), pairs("ab"))
