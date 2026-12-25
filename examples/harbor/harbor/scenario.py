"""Scenarios come from TOML files; every mistake in them is reported at once."""
from __future__ import annotations

import random
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterator

from .model import Container, Kind, Ship, Tariff, Urgency
from .policies import POLICIES, Quay
from .roads import Point, RoadMap
from .units import Money, UnitError, minutes
from .yard import BLOCKS, Block, Yard


class ScenarioError(Exception):
    def __init__(self, source: str, problems: list[str]) -> None:
        super().__init__(f"{source}: {len(problems)} problem{'s' if len(problems) != 1 else ''}")
        self.problems = problems


@dataclass
class Traffic:
    """How ships arrive."""
    every: float = 240.0
    cargo: tuple[int, int] = (10, 40)
    mix: dict[Kind, float] = field(default_factory=lambda: {Kind.DRY: 1.0})
    express: float = 0.1
    names: list[str] = field(default_factory=lambda: ["Aurora", "Borealis", "Cygnus"])


@dataclass
class Scenario:
    name: str
    quays: list[Quay]
    blocks: list[tuple[str, str, int, int]]
    roads: dict[str, Any]
    traffic: Traffic
    trucks: int = 4
    policy: str = "fifo"
    length: float = 7 * 1440.0
    seed: int = 1
    tariff: Tariff = Tariff()
    storms: list[tuple[float, float]] = field(default_factory=list)

    def new_quays(self) -> list[Quay]:
        return [replace(q, ship=None) for q in self.quays]

    def new_yard(self) -> Yard:
        return Yard([BLOCKS[kind](name, bays, height) for name, kind, bays, height in self.blocks])

    def new_map(self) -> RoadMap:
        places = {name: Point(*map(float, xy)) for name, xy in self.roads["places"].items()}
        roads = RoadMap(places)
        for way in self.roads["ways"]:
            roads.road(*way)
        for way in self.roads.get("oneway", []):
            roads.road(*way, oneway=True)
        return roads

    def ships(self, rng: random.Random) -> Iterator[Ship]:
        """An endless row of ships."""
        time, number, box = 0.0, 0, 100_000
        kinds, weights = list(self.traffic.mix), list(self.traffic.mix.values())
        while True:
            time += rng.expovariate(1 / self.traffic.every)
            number += 1
            cargo = []
            for kind in rng.choices(kinds, weights, k=rng.randint(*self.traffic.cargo)):
                box += rng.randint(1, 9)
                code = f"HRBU{box}"
                cargo.append(Container(f"{code}{Container.check_digit(code)}", kind, rng.choice((1, 2, 2))))
            urgency = Urgency.EXPRESS if rng.random() < self.traffic.express else rng.choice(
                [Urgency.NORMAL, Urgency.NORMAL, Urgency.FLEXIBLE])
            name = f"{rng.choice(self.traffic.names)} {roman(number)}"
            ship = Ship(time, name, rng.randrange(80, 301, 20), cargo, urgency)
            ship.due = time + ship.work() * (1.5 if urgency is Urgency.EXPRESS else 3) + 120
            yield ship


def roman(number: int) -> str:
    out = ""
    for value, letters in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                           (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        times, number = divmod(number, value)
        out += letters * times
    return out


class _Reader:
    """Collects problems instead of stopping at the first one."""

    def __init__(self, source: str, data: dict[str, Any]) -> None:
        self.source = source
        self.data = data
        self.problems: list[str] = []

    def problem(self, where: str, what: object) -> None:
        self.problems.append(f"{where}: {what}")

    def get(self, table: dict[str, Any], where: str, key: str, kind: type, default: Any = None) -> Any:
        value = table.get(key, default)
        if value is None:
            self.problem(where, f"'{key}' is missing")
        elif kind is float and type(value) is int:
            return float(value)
        elif not isinstance(value, kind):
            self.problem(where, f"'{key}' should be {kind.__name__}, not {type(value).__name__}")
        else:
            return value
        return kind()

    def time(self, table: dict[str, Any], where: str, key: str, default: str) -> float:
        try:
            return minutes(table.get(key, default))
        except UnitError as e:
            self.problem(where, e)
            return 1.0

    def read(self) -> Scenario:
        port = self.get(self.data, self.source, "port", dict)
        quays = []
        for i, row in enumerate(self.get(self.data, self.source, "quay", list), 1):
            where = f"quay {i}"
            quay = Quay(self.get(row, where, "name", str), self.get(row, where, "length", int),
                        self.get(row, where, "cranes", int, 1))
            if quay.length <= 0:
                self.problem(where, f"length {quay.length} is not positive")
            quays.append(quay)
        blocks = []
        for i, row in enumerate(self.get(self.data, self.source, "block", list), 1):
            where = f"block {i}"
            kind = self.get(row, where, "kind", str)
            if kind not in BLOCKS:
                self.problem(where, f"unknown kind {kind!r}, expected one of {', '.join(sorted(BLOCKS))}")
            blocks.append((self.get(row, where, "name", str), kind,
                           self.get(row, where, "bays", int), self.get(row, where, "height", int, 4)))
        roads = self.get(self.data, self.source, "roads", dict)
        known = set(self.get(roads, "roads", "places", dict))
        for way in self.get(roads, "roads", "ways", list):
            if missing := [p for p in way if p not in known]:
                self.problem("roads", f"unknown place{'s'[:len(missing) > 1]} {', '.join(missing)}")
        for name in [q.name for q in quays] + [b[0] for b in blocks]:
            if name not in known:
                self.problem("roads", f"{name!r} has no place on the map")
        policy = self.get(port, "port", "policy", str, "fifo")
        if policy not in POLICIES:
            self.problem("port", f"unknown policy {policy!r}")
        scenario = Scenario(
            name=self.get(port, "port", "name", str), quays=quays, blocks=blocks, roads=roads,
            traffic=self.traffic(self.data.get("traffic", {})), trucks=self.get(port, "port", "trucks", int, 4),
            policy=policy, length=self.time(port, "port", "length", "7 days"),
            seed=self.get(port, "port", "seed", int, 1), tariff=self.tariff(self.data.get("tariff", {})),
            storms=[(self.time(s, "storm", "at", "0m"), self.time(s, "storm", "lasts", "1h"))
                    for s in self.data.get("storm", [])])
        if self.problems:
            raise ScenarioError(self.source, self.problems)
        return scenario

    def traffic(self, table: dict[str, Any]) -> Traffic:
        plain = Traffic()
        mix: dict[Kind, float] = {}
        for name, weight in table.get("mix", {"dry": 1}).items():
            try:
                mix[Kind(name)] = float(weight)
            except ValueError as e:
                self.problem("traffic", e)
        low, high = table.get("cargo", plain.cargo)
        if low > high:
            self.problem("traffic", f"cargo from {low} to {high}")
        return Traffic(self.time(table, "traffic", "every", "4h"), (low, high), mix,
                       self.get(table, "traffic", "express", float, plain.express),
                       table.get("names", plain.names))

    def tariff(self, table: dict[str, Any]) -> Tariff:
        prices = {}
        for key, value in table.items():
            if key not in ("berth_hour", "move", "late_hour", "storage_day"):
                self.problem("tariff", f"unknown price {key!r}")
                continue
            try:
                prices[key] = Money.of(value)
            except UnitError as e:
                self.problem("tariff", e)
        return replace(Tariff(), **prices)


def load(path: Path) -> Scenario:
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except tomllib.TOMLDecodeError as e:
        raise ScenarioError(path.name, [f"not valid TOML: {e}"]) from e
    return _Reader(path.name, data).read()
