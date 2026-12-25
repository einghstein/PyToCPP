"""replace(x, **changes), and replace() of objects whose class only the running program knows."""
from dataclasses import dataclass, field, replace
from typing import Any


@dataclass(frozen=True)
class Price:
    cents: int


@dataclass(frozen=True)
class Tariff:
    berth: Price = Price(400)
    move: Price = Price(95)
    steps: tuple[tuple[int, float], ...] = ((500, 0.1),)


@dataclass
class Item:
    name: str
    count: int = 1
    tags: list[str] = field(default_factory=list)
    total: int = field(init=False)

    def __post_init__(self) -> None:
        self.total = self.count * 10


@dataclass
class Other:
    name: str
    weight: float = 2.5


def tariff(table: dict[str, int]) -> Tariff:
    prices = {}
    for key, value in table.items():
        prices[key] = Price(value)
    return replace(Tariff(), **prices)


print(tariff({}), tariff({"move": 5}), tariff({"move": 5, "berth": 6}).berth)
try:
    tariff({"tip": 5})
except TypeError as e:
    print(e)

item = Item("a", 2, ["x"])
changes: dict[str, Any] = {"count": 7}
copy = replace(item, **changes)
print(copy, copy.tags is item.tags, item)
print(replace(item, name="b", **changes), replace(item, **changes, **{"name": "c"}))
try:
    replace(item, **{"total": 3})
except TypeError as e:
    print(e)

things: list[Any] = [item, Other("o"), 5]
for thing in things:
    try:
        new = replace(thing, name="new")
        print(new, type(new).__name__, new == thing)
    except TypeError as e:
        print("TypeError", e)
