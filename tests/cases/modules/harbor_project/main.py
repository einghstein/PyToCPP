# The example port simulator: its event kernel used alone, its parts, and its command line.
import random
import tempfile
from pathlib import Path

from harbor.cli import main as harbor
from harbor.kernel import Environment, Interrupt, Resource, SimulationError, Store
from harbor.model import Container, Kind, Needs, Ship, Urgency
from harbor.stats import Level, Samples, Tally, confidence
from harbor.units import Money, UnitError, minutes, span
from harbor.yard import DryBlock, HazardBlock, ReeferBlock, Yard, YardFull

SMALL = '''
[port]
name = "Toy"
trucks = 2
length = "30h"
seed = 4
[[quay]]
name = "Q"
length = 260
cranes = 2
[[block]]
name = "A"
kind = "dry"
bays = 9
height = 3
[[block]]
name = "R"
kind = "reefer"
bays = 5
height = 3
[roads]
ways = [["Q", "X", "A"], ["X", "R"]]
places = { Q = [0, 0], X = [100, 0], A = [300, 40], R = [90, 500] }
[traffic]
every = "2h"
cargo = [2, 9]
mix = { dry = 3, reefer = 1 }
[tariff]
move = "12.50 EUR"
[[storm]]
at = "4h 5min"
lasts = "45min"
'''


def kernel() -> None:
    env = Environment()
    desk = Resource(env, 1, "desk")
    shelf: Store[str] = Store(env, limit=2)

    def customer(name: str, needs: float, priority: int):
        with desk.request(priority) as place:
            yield place
            print(f"{env.now:5.1f} {name} is served")
            yield env.timeout(needs)
        yield shelf.put(name)
        return needs * 2

    def sleeper():
        try:
            yield env.timeout(100)
        except Interrupt as wake:
            print(f"{env.now:5.1f} woken by {wake.cause}")
            return "early"
        return "late"

    def cleaner(first):
        nap = env.process(sleeper(), "nap")
        both = yield env.all_of([first, env.timeout(3, "tick")])
        print(f"{env.now:5.1f} {sorted(map(str, both.values()))}")
        nap.interrupt("cleaner")
        print("nap:", (yield nap), nap.is_alive)
        one = yield env.timeout(9, "slow") | env.timeout(1, "fast")
        print(f"{env.now:5.1f} {list(one.values())}")
        for _ in range(3):
            print(f"{env.now:5.1f} took {(yield shelf.get())}")

    a = env.process(customer("ann", 4, 1), "ann")
    env.process(customer("bob", 2, 5), "bob")
    env.process(customer("cy", 1, 0), "cy")
    done = env.process(cleaner(a), "cleaner")
    env.run(until=done)
    print(env.now, env.steps, desk.served, round(desk.utilization(), 3), len(shelf), a)

    def careless():
        yield env.timeout(5)

    process = env.process(careless(), "careless")
    env.run(until=env.now + 1)
    process.interrupt("fire")
    for attempt in (lambda: env.run(), lambda: process.interrupt("again"), lambda: a.succeed(), lambda: env.timeout(-1)):
        try:
            attempt()
        except (SimulationError, ValueError) as e:
            print(type(e).__name__, e)


def parts() -> None:
    print(Money.of("1234.5 EUR"), Money.of(-0.05), sum([Money(150), Money(275)]), Money(1000) / Money(400), Money(1000) / 3)
    print(max(Money(3), Money(20)), Money(5) >= Money(5), f"[{Money(99):>12}]", 1.5 * Money(3), bool(Money(0)))
    for text in ("1h 30min", "2 days", 15, "90", "3h later"):
        try:
            print(minutes(text), span(minutes(text)))
        except UnitError as e:
            print(e)
    tally, samples = Tally("t"), Samples("s")
    for v in (3.0, 1.5, 9.25, 4.0):
        tally += v
        samples += v
    print(tally.summary(), samples.summary(), list(samples.histogram(2)))
    print(tally.merge(samples).summary(), [round(x, 6) for x in confidence([1, 2, 4])])
    level = Level("l")
    for time, value in ((1, 4), (3, 2), (3, 5), (8, 0)):
        level.set(value, time)
    print(level, level.average(10), [level.at(t) for t in (0, 1, 2.5, 3, 9)])

    yard = Yard([DryBlock("D", 2, 2), ReeferBlock("R", 1, 3), HazardBlock("H", 4, 1)])
    for i, kind in enumerate("dry dry reefer hazard dry reefer hazard dry dry hazard reefer".split()):
        box = Container(f"C{i}", Kind(kind))
        try:
            print(box.number, yard.store(box), box.needs, Needs.POWER in box.needs)
        except YardFull as e:
            print(e)
    print([block.draw() for block in yard.blocks.values()], yard.by_kind(), round(yard.fill, 3))
    print(yard.take("C0"), yard.reshuffles, len(yard))
    try:
        yard.take("C0")
    except KeyError as e:
        print(e)
    ships = [Ship(5.0, "b", 100), Ship(2.0, "a", 200, urgency=Urgency.EXPRESS), Ship(2.0, "c", 90)]
    print([s.name for s in sorted(ships)], ships[0] < ships[1], ships[1] == ships[2], ships[1])


def command_line(folder: Path) -> None:
    path = folder / "toy.toml"
    path.write_text(SMALL, encoding="utf-8")
    (folder / "bad.toml").write_text(SMALL.replace('"dry"', '"wet"').replace("cranes = 2", 'cranes = "2"'), encoding="utf-8")
    (folder / "worse.toml").write_text("[port\n", encoding="utf-8")
    for line in ("run {} --trace storm berth", "run {} --policy urgent --format json --length 9h", "run {} --format csv --seed 8",
                 "run {} --format ships --policy weighted", "compare {} -n 2 -j 3 --tune", "plan {} -n 5 --exact",
                 "way {} A R --close Q-X", "way {} Q Z", "check {} {bad} {worse}"):
        words = [w.format(path, bad=folder / "bad.toml", worse=folder / "worse.toml") for w in line.split()]
        print("$", line, "->", harbor(words))


kernel()
parts()
with tempfile.TemporaryDirectory() as name:
    command_line(Path(name))
print(random.Random(1).random())
