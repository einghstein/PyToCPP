from __future__ import annotations

from dataclasses import dataclass, field, fields, asdict, replace
from typing import Any, Optional


@dataclass
class Point:
    x: int
    y: int = 0
    tags: list[str] = field(default_factory=list, repr=False, compare=False)
    cache: Optional[dict[str, float]] = field(default=None, init=False)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Point:
        known = {f.name for f in fields(cls) if f.init}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def show(self) -> str:
        return ", ".join(f"{f.name}={getattr(self, f.name)!r}" for f in fields(self) if f.repr)


@dataclass
class Named(Point):
    name: str = "?"
    size: float = field(default=1.5, kw_only=True)


def names(p: Point) -> list[str]:
    return [f.name for f in fields(p)]


def moved(p: Point) -> Point:
    return replace(p, x=p.x + 1, y=-1)


p, q = Point(1, 2, ["a"]), Named(3, name="n")
print(p.show(), "|", q.show())
print(names(p), names(q), [f.name for f in fields(Point)], len(fields(q)))
for f in fields(Named):
    print(f.name, f.type, f.init, f.repr, f.compare, f.kw_only)
print(moved(p), moved(q), asdict(moved(q)))
print(Point.from_dict({"x": 5, "y": 6, "z": 7}), Named.from_dict({"x": 5, "name": "k", "size": 2.0, "cache": 3}))
first, *rest = fields(q)
print(first.name, [r.name for r in rest], "size" in {f.name: 1 for f in fields(q)})
changes = sorted(f.name for f in fields(q) if getattr(p, f.name, None) != getattr(q, f.name))
print(changes)
