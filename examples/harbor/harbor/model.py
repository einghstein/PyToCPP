"""What there is in a port."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum, Flag, auto
from functools import cached_property
from typing import ClassVar, NamedTuple, Optional

from .units import Money, clock


class Kind(Enum):
    DRY = "dry"
    REEFER = "reefer"
    HAZARD = "hazard"

    @property
    def letter(self) -> str:
        return self.value[0].upper()


class Urgency(IntEnum):
    EXPRESS = 0
    NORMAL = 5
    FLEXIBLE = 9


class Needs(Flag):
    NOTHING = 0
    POWER = auto()
    DISTANCE = auto()
    INSPECTION = auto()


NEEDS = {
    Kind.DRY: Needs.NOTHING,
    Kind.REEFER: Needs.POWER,
    Kind.HAZARD: Needs.DISTANCE | Needs.INSPECTION,
}


class Spot(NamedTuple):
    """A place in the yard."""
    block: str
    bay: int
    tier: int

    def __str__(self) -> str:
        return f"{self.block}{self.bay:02d}.{self.tier}"


@dataclass(slots=True)
class Container:
    number: str
    kind: Kind
    size: int = 1                          # in TEU
    spot: Optional[Spot] = None
    moves: int = 0

    @property
    def needs(self) -> Needs:
        return NEEDS[self.kind]

    @staticmethod
    def check_digit(code: str) -> int:
        """ISO 6346: letters count 10 to 38 without the multiples of 11."""
        values = {}
        value = 10
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            if value % 11 == 0:
                value += 1
            values[letter] = value
            value += 1
        total = sum((values[c] if c.isalpha() else int(c)) * 2 ** i for i, c in enumerate(code))
        return total % 11 % 10


@dataclass(order=True)
class Ship:
    arrival: float
    name: str = field(compare=False)
    length: int = field(compare=False)
    cargo: list[Container] = field(compare=False, default_factory=list, repr=False)
    urgency: Urgency = field(compare=False, default=Urgency.NORMAL)
    due: float = field(compare=False, default=float("inf"))
    berthed: Optional[float] = field(compare=False, default=None)
    left: Optional[float] = field(compare=False, default=None)

    MOVE_TIME: ClassVar[float] = 4.0

    def __post_init__(self) -> None:
        if self.length <= 0:
            raise ValueError(f"ship {self.name} has no length")

    @cached_property
    def teu(self) -> int:
        return sum(c.size for c in self.cargo)

    @property
    def waited(self) -> float:
        if self.berthed is None:
            raise ValueError(f"{self.name} has no berth yet")
        return self.berthed - self.arrival

    @property
    def late(self) -> float:
        return max(0.0, self.left - self.due) if self.left is not None else 0.0

    def work(self, cranes: int = 1) -> float:
        """Minutes of unloading with so many cranes, which get in each other's way."""
        return len(self.cargo) * self.MOVE_TIME / cranes ** 0.9

    def __str__(self) -> str:
        return f"{self.name} ({self.length} m, {self.teu} TEU, {clock(self.arrival)})"


@dataclass(frozen=True)
class Tariff:
    berth_hour: Money = Money(40_000)
    move: Money = Money(9_500)
    late_hour: Money = Money(120_000)
    storage_day: Money = Money(1_250)
    discounts: tuple[tuple[int, float], ...] = ((500, 0.1), (200, 0.05))

    def discount(self, teu: int) -> float:
        return next((share for least, share in self.discounts if teu >= least), 0.0)

    def bill(self, ship: Ship) -> dict[str, Money]:
        if ship.berthed is None or ship.left is None:
            raise ValueError(f"{ship.name} is still here")
        hours = (ship.left - ship.berthed) / 60
        lines = {"berth": self.berth_hour * hours, "moves": self.move * len(ship.cargo)}
        if share := self.discount(ship.teu):
            lines["discount"] = -(lines["moves"] * share)
        if ship.late:
            lines["refund"] = -(self.late_hour * (ship.late / 60))
        return lines
