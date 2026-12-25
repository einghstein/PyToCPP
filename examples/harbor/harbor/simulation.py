"""Puts the parts together: processes for ships, cranes, trucks and the weather."""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Generator

from .kernel import Environment, Event, Interrupt, Process, Resource, Store
from .model import Container, Needs, Ship
from .policies import POLICIES, Policy, Quay
from .scenario import Scenario
from .stats import Level, Samples, Tally
from .trace import Trace
from .units import Money, span
from .yard import YardFull

Steps = Generator[Event, Any, Any]


@dataclass
class Result:
    scenario: str
    policy: str
    ships: list[Ship] = field(default_factory=list)
    turned_away: int = 0
    income: Money = Money(0)
    lines: Counter[str] = field(default_factory=Counter)
    waiting: Samples = field(default_factory=lambda: Samples("waiting"))
    handling: Tally = field(default_factory=lambda: Tally("handling"))
    queue: Level = field(default_factory=lambda: Level("queue"))
    fill: Level = field(default_factory=lambda: Level("yard"))
    trucks: float = 0.0
    reshuffles: int = 0
    lost_to_storms: float = 0.0
    steps: int = 0

    @property
    def late(self) -> list[Ship]:
        return [s for s in self.ships if s.late > 0]


class Port:
    SPEED = 250.0                                             # metres in a minute

    def __init__(self, scenario: Scenario, *, seed: int | None = None, policy: str | None = None) -> None:
        self.scenario = scenario
        self.rng = random.Random(scenario.seed if seed is None else seed)
        self.env = Environment()
        self.trace = Trace()
        self.quays = scenario.new_quays()
        self.yard = scenario.new_yard()
        self.roads = scenario.new_map()
        self.policy: Policy = POLICIES[policy or scenario.policy]
        self.trucks = Resource(self.env, scenario.trucks, "trucks")
        self.gate: Store[Container] = Store(self.env, limit=30)
        self.waiting: list[Ship] = []
        self.berths: dict[str, Event] = {}
        self.lifting: dict[str, Process] = {}                 # cranes with a container in the air
        self.calm: Event | None = None
        self.stops: Counter[str] = Counter()
        self.result = Result(scenario.name, policy or scenario.policy)

    # -- running -------------------------------------------------------------
    def run(self) -> Result:
        self.env.process(self.arrivals(), "arrivals")
        self.env.process(self.collectors(), "collectors")
        for at, lasts in self.scenario.storms:
            self.env.process(self.storm(at, lasts), "storm")
        self.env.run(until=self.scenario.length)
        self.result.trucks = self.trucks.utilization()
        self.result.reshuffles = self.yard.reshuffles
        self.result.steps = self.env.steps
        return self.result

    def note(self, topic: str, text: str) -> None:
        self.trace.note(self.env.now, topic, text)

    # -- processes -------------------------------------------------------------
    def arrivals(self) -> Steps:
        longest = max(q.length for q in self.quays)
        for ship in self.scenario.ships(self.rng):
            yield self.env.timeout(ship.arrival - self.env.now)
            if ship.length > longest:
                self.result.turned_away += 1
                self.note("away", f"{ship.name} is too long ({ship.length} m)")
                continue
            self.env.process(self.visit(ship), ship.name)

    def visit(self, ship: Ship) -> Steps:
        self.note("arrive", str(ship))
        self.waiting.append(ship)
        self.result.queue.change(+1, self.env.now)
        berth = self.berths[ship.name] = self.env.event()
        self.assign()
        quay: Quay = yield berth
        ship.berthed = self.env.now
        self.result.waiting.add(ship.waited)
        self.note("berth", f"{ship.name} at {quay.name} after {span(ship.waited)}")

        todo: Store[Container] = Store(self.env)
        for container in sorted(ship.cargo, key=lambda c: (c.kind.value, c.number)):
            todo.put(container)
        cranes = [self.env.process(self.crane(quay, todo), f"{quay.name}/{i}") for i in range(quay.cranes)]
        done = yield self.env.all_of(cranes)
        moved = sum(done.values())

        ship.left = self.env.now
        quay.ship = None
        self.result.handling += ship.left - ship.berthed
        self.settle(ship)
        self.note("leave", f"{ship.name}, {moved} moves in {span(ship.left - ship.berthed)}"
                           + (f", {span(ship.late)} late" if ship.late else ""))
        self.assign()

    def crane(self, quay: Quay, todo: Store[Container]) -> Steps:
        """Returns how many containers this crane has moved."""
        moved = 0
        me = self.env.active
        assert me is not None
        while len(todo):
            container: Container = yield todo.get()
            left = Ship.MOVE_TIME * self.rng.triangular(0.8, 1.8, 1.0)
            while left > 0:
                if self.calm is not None and not self.calm.processed:
                    yield self.calm
                started = self.env.now
                self.lifting[me.name] = me
                try:
                    yield self.env.timeout(left)
                    left = 0
                except Interrupt as stop:
                    left -= self.env.now - started
                    self.stops[stop.cause] += 1
                finally:
                    del self.lifting[me.name]
            yield from self.haul(container, quay.name)
            moved += 1
        return moved

    def haul(self, container: Container, start: str) -> Steps:
        with self.trucks.request(priority=0 if container.needs else 1) as truck:
            yield truck
            try:
                spot = self.yard.store(container)
            except YardFull as problem:
                self.note("full", str(problem))
                yield self.env.timeout(60)                    # to another port, by road
                return
            self.result.fill.set(self.yard.fill, self.env.now)
            yield self.env.timeout(self.roads.distance(start, spot.block) / self.SPEED)
            if Needs.INSPECTION in container.needs:
                yield self.env.timeout(self.rng.uniform(5, 15))
        yield self.gate.put(container)

    def collectors(self) -> Steps:
        """Lorries fetch the containers some time after they came."""
        while True:
            container = yield self.gate.get()
            self.env.process(self.pick_up(container), container.number)

    def pick_up(self, container: Container) -> Steps:
        yield self.env.timeout(self.rng.gammavariate(2.0, 720))
        with self.trucks.request(priority=2) as truck:
            yield truck
            taken, above = self.yard.take(container.number)
            yield self.env.timeout(3 + 2 * above)
        self.result.fill.set(self.yard.fill, self.env.now)
        days = 1 + int(above > 0)
        self.earn("storage", self.scenario.tariff.storage_day * (days * taken.size))

    def storm(self, at: float, lasts: float) -> Steps:
        yield self.env.timeout(at)
        self.calm = self.env.event()
        stopped = list(self.lifting.values())
        self.note("storm", f"{len(stopped)} cranes stop for {span(lasts)}")
        for crane in stopped:
            crane.interrupt("storm")
        yield self.env.timeout(lasts)
        self.result.lost_to_storms += lasts * len(stopped)
        self.calm.succeed()
        self.note("storm", f"over, {self.stops.total()} stops so far")

    # -- decisions and money ----------------------------------------------------
    def assign(self) -> None:
        while self.waiting:
            choice = self.policy(self.waiting, self.quays, self.env.now)
            if choice is None:
                break
            ship, quay = choice
            self.waiting.remove(ship)
            self.result.queue.change(-1, self.env.now)
            quay.ship = ship
            self.berths.pop(ship.name).succeed(quay)

    def settle(self, ship: Ship) -> None:
        self.result.ships.append(ship)
        for line, amount in self.scenario.tariff.bill(ship).items():
            self.earn(line, amount)

    def earn(self, line: str, amount: Money) -> None:
        self.result.lines[line] += amount.cents
        self.result.income += amount
