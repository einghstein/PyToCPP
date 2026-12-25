"""Which ship goes to which berth?  Policies register themselves by name."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol, Sequence, TypeVar

from .model import Ship


@dataclass
class Quay:
    """A berth: so long, with so many cranes."""
    name: str
    length: int
    cranes: int
    ship: Ship | None = None

    def fits(self, ship: Ship) -> bool:
        return self.ship is None and ship.length <= self.length


Choice = tuple[Ship, Quay]


class Policy(Protocol):
    def __call__(self, waiting: Sequence[Ship], quays: Sequence[Quay], now: float) -> Choice | None: ...


POLICIES: dict[str, Policy] = {}
P = TypeVar("P", bound=Callable[..., object])


def policy(name: str) -> Callable[[P], P]:
    def register(func: P) -> P:
        if name in POLICIES:
            raise ValueError(f"two policies are called {name}")
        POLICIES[name] = func
        return func
    return register


@policy("fifo")
def first_come(waiting: Sequence[Ship], quays: Sequence[Quay], now: float) -> Choice | None:
    """The ship that came first; nobody overtakes."""
    ship = min(waiting)
    free = [q for q in quays if q.fits(ship)]
    return (ship, min(free, key=lambda q: q.length)) if free else None


@policy("shortest")
def shortest_work(waiting: Sequence[Ship], quays: Sequence[Quay], now: float) -> Choice | None:
    """The pair with the least work."""
    pairs = [(s, q) for s in waiting for q in quays if q.fits(s)]
    return min(pairs, key=lambda pair: (pair[0].work(pair[1].cranes), pair[0].name), default=None)


@policy("urgent")
def most_urgent(waiting: Sequence[Ship], quays: Sequence[Quay], now: float) -> Choice | None:
    """Express ships first, then those with the least slack."""
    def rank(ship: Ship) -> tuple[int, float, float]:
        return ship.urgency, ship.due - now - ship.work(), ship.arrival

    for ship in sorted(waiting, key=rank):
        free = [q for q in quays if q.fits(ship)]
        if free:
            return ship, max(free, key=lambda q: (q.cranes, -q.length))
    return None


class Weighted:
    """Balances waiting against work; the weight can be tuned."""

    def __init__(self, patience: float) -> None:
        self.patience = patience

    def __call__(self, waiting: Sequence[Ship], quays: Sequence[Quay], now: float) -> Choice | None:
        best: Choice | None = None
        lowest = float("inf")
        for ship in waiting:
            for quay in filter(lambda q: q.fits(ship), quays):
                cost = ship.work(quay.cranes) - self.patience * (now - ship.arrival) + (quay.length - ship.length) / 10
                if cost < lowest:
                    best, lowest = (ship, quay), cost
        return best


POLICIES["weighted"] = Weighted(0.5)
