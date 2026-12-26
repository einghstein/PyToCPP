"""object(): markers for "no value given", locks, keys."""
from __future__ import annotations

from typing import Any

MISSING = object()
MARKS: dict[str, object] = {"start": object(), "end": object()}


class Node:
    empty = object()

    def __init__(self, value: Any = MISSING) -> None:
        self.value = value
        self.key = object()

    def filled(self) -> bool:
        return self.value is not MISSING


def make():
    return object()


def get(data: dict, name: str, default: Any = MISSING) -> Any:
    found = data.get(name, default)
    if found is MISSING:
        raise KeyError(name)
    return found


def describe(x: object) -> str:
    if x is MARKS["start"]:
        return "start"
    if x == MARKS["end"]:
        return "end"
    return type(x).__name__


many = [object() for _ in range(3)]
print(len(many), len(set(many)), many[0] is many[1], MISSING in many, many[2] == many[2], many.index(many[1]))
print(Node.empty is Node.empty, Node().key is Node().key, make() is make(), isinstance(MISSING, object), type(MISSING).__name__)
print(Node().filled(), Node(None).filled(), Node(0).filled())
print(get({"a": 1}, "a"), get({}, "a", None))
try:
    get({}, "b")
except KeyError as e:
    print("KeyError", e)
print([describe(x) for x in [MARKS["end"], MARKS["start"], object(), 5, "text"]])
owners = {many[0]: "zero", many[1]: "one"}
print(owners[many[1]], owners.get(many[2]), hash(many[0]) == hash(many[0]), bool(MISSING), repr(MISSING).startswith("<object object at 0x"))
pair = (object(), object())
print(pair[0] is pair[1], pair[0] != pair[1])
