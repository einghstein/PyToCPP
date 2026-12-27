"""is_dataclass() and fields() of values whose class is known only at run time."""
import dataclasses
from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any


@dataclass
class Point:
    x: int
    y: int = 2


@dataclass
class Named(Point):
    name: str = "n"
    secret: int = field(default=0, repr=False)


class Plain:
    def __init__(self) -> None:
        self.x = 1


class Child(Named):
    pass


def describe(value: Any) -> str:
    if is_dataclass(value):
        return type(value).__name__ + str({f.name: getattr(value, f.name) for f in fields(value) if f.repr})
    return repr(value) if isinstance(value, (int, str, list, dict, type(None))) else "plain"


for value in (Point(1), Named(3, name="z"), Plain(), Child(5, 6), 7, "text", [1], None, {"a": 1}):
    print(describe(value))
p: Point = Named(1, 2)
print(is_dataclass(p), is_dataclass(Point), dataclasses.is_dataclass(Plain), is_dataclass(3), is_dataclass(Plain()))
print([f.name for f in dataclasses.fields(p)], [f.name for f in fields(Point)])
unknown: Any = Plain()
try:
    fields(unknown)
except TypeError as e:
    print(e)
