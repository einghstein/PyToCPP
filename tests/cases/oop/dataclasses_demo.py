from dataclasses import FrozenInstanceError, asdict, astuple, dataclass, field, replace


@dataclass
class Item:
    name: str
    price: float
    qty: int = 1
    tags: list[str] = field(default_factory=list)

    def total(self) -> float:
        return self.price * self.qty


@dataclass(order=True)
class Card:
    rank: int
    suit: str = "S"


@dataclass(frozen=True)
class Coord:
    x: int
    y: int

    def moved(self, dx: int) -> "Coord":
        return replace(self, x=self.x + dx)


@dataclass
class Counter:
    start: int = 0
    doubled: int = field(init=False)

    def __post_init__(self) -> None:
        self.doubled = self.start * 2


a = Item("pen", 1.5)
b = Item("pad", 3.0, 4, ["paper"])
a.tags.append("ink")
print(a)
print(b, b.total())
print(Item("pen", 1.5, tags=["ink"]) == a, a == b, Item("x", 0.0).tags)
cards = [Card(5, "H"), Card(2), Card(5, "C"), Card(13)]
print(sorted(cards))
print(max(cards), Card(2) < Card(2, "T"), Card(3) >= Card(3))
c = Coord(1, 2)
print(c, c.moved(5), c == Coord(1, 2), len({c, Coord(1, 2), Coord(2, 1)}))
try:
    c.x = 10
except FrozenInstanceError:
    print("frozen")
print(asdict(b))
print(astuple(c))
print(Counter(21), Counter())
