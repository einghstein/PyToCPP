"""The best plan for ships that are known in advance."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import reduce
from itertools import islice, permutations
from typing import Iterator, Sequence

from .model import Ship, Urgency
from .policies import Quay

WEIGHT = {Urgency.EXPRESS: 5.0, Urgency.NORMAL: 2.0, Urgency.FLEXIBLE: 1.0}


@dataclass(frozen=True)
class Slot:
    ship: Ship
    quay: Quay
    start: float

    @property
    def end(self) -> float:
        return self.start + self.ship.work(self.quay.cranes)

    @property
    def cost(self) -> float:
        return WEIGHT[self.ship.urgency] * (self.start - self.ship.arrival) + 10 * max(0.0, self.end - self.ship.due)


Plan = tuple[Slot, ...]


def cost(plan: Plan) -> float:
    return math.fsum(slot.cost for slot in plan)


def build(order: Sequence[Ship], quays: Sequence[Quay]) -> Plan:
    """Every ship in turn takes the quay where it is ready first."""
    def place(state: tuple[dict[str, float], Plan], ship: Ship) -> tuple[dict[str, float], Plan]:
        free, plan = state
        slot = min((Slot(ship, q, max(free[q.name], ship.arrival)) for q in quays if ship.length <= q.length),
                   key=lambda s: (s.end, s.quay.name))
        return {**free, slot.quay.name: slot.end}, plan + (slot,)

    start: tuple[dict[str, float], Plan] = ({q.name: 0.0 for q in quays}, ())
    return reduce(place, order, start)[1]


def exhaustive(ships: Sequence[Ship], quays: Sequence[Quay]) -> Plan:
    if len(ships) > 8:
        raise ValueError(f"{math.factorial(len(ships)):,} orders are too many")
    return min((build(order, quays) for order in permutations(ships)), key=cost)


def branch_and_bound(ships: Sequence[Ship], quays: Sequence[Quay]) -> tuple[Plan, int]:
    """The same answer as ``exhaustive``, without looking at hopeless orders."""
    best = build(sorted(ships), quays)
    limit = cost(best)
    looked = 0

    def extend(done: list[Ship], left: frozenset[int]) -> None:
        nonlocal best, limit, looked
        looked += 1
        plan = build(done, quays)
        total = cost(plan)
        if total >= limit:
            return
        if not left:
            best, limit = plan, total
            return
        for i in sorted(left, key=lambda i: ships[i].arrival):
            extend([*done, ships[i]], left - {i})

    extend([], frozenset(range(len(ships))))
    return best, looked


def anneal(ships: Sequence[Ship], quays: Sequence[Quay], rng: random.Random,
           heat: float = 200.0, cooling: float = 0.995) -> Iterator[tuple[int, float, Plan]]:
    """Simulated annealing; yields every better plan it finds."""
    order = sorted(ships)
    now = build(order, quays)
    cheapest = cost(now)
    yield 0, cheapest, now
    step, current = 0, cheapest
    while heat > 0.5:
        step += 1
        i, j = sorted(rng.sample(range(len(order)), 2))
        other = order.copy()
        if rng.random() < 0.5:
            other[i], other[j] = other[j], other[i]
        else:
            other[i:j + 1] = reversed(other[i:j + 1])
        plan = build(other, quays)
        price = cost(plan)
        if price <= current or rng.random() < math.exp((current - price) / heat):
            order, current = other, price
            if price < cheapest - 1e-9:
                cheapest = price
                yield step, price, plan
        heat *= cooling


def gantt(plan: Plan, width: int = 64) -> str:
    end = max((s.end for s in plan), default=1.0)
    rows = []
    for name in sorted({s.quay.name for s in plan}):
        row = [" "] * width
        for i, slot in enumerate(plan):
            if slot.quay.name == name:
                left, right = (int(t / end * (width - 1)) for t in (slot.start, slot.end))
                row[left:right + 1] = chr(ord("A") + i % 26) * (right + 1 - left)
        rows.append(f"{name:<8}|{''.join(row)}|")
    return "\n".join(rows)


def first_ships(source: Iterator[Ship], quays: Sequence[Quay], number: int) -> list[Ship]:
    longest = max(q.length for q in quays)
    return list(islice((s for s in source if s.length <= longest), number))
