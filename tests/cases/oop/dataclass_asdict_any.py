from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Point:
    x: int
    y: int


@dataclass
class Path:
    name: str
    points: list[Point] = field(default_factory=list)
    best: dict[str, Point] = field(default_factory=dict)
    more: Any = None


class Other:
    x = 1


def show(value: Any) -> None:
    try:
        data = asdict(value)
        print(data, len(data), sorted(data))
    except TypeError as e:
        print("TypeError:", e)


items: list[Any] = [Point(1, 2), Path("p", [Point(3, 4)], {"a": Point(5, 6)}, (Point(7, 8), 1)),
                    Other(), None, 5, "x", {"a": 1}]
for item in items:
    show(item)
p = Path("q", [Point(1, 1)])
d = asdict(p)
d["points"][0]["x"] = 50
print(p, d)
store: dict[Any, Any] = {"b": Point(9, 9), "a": Point(0, 0)}
print({name: asdict(e) for name, e in sorted(store.items())})
