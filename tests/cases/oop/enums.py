from enum import Enum, IntEnum, auto


class Color(Enum):
    RED = auto()
    GREEN = auto()
    BLUE = auto()

    def describe(self) -> str:
        return self.name.title()


class Priority(IntEnum):
    LOW = 1
    MEDIUM = 5
    HIGH = 10


class Planet(Enum):
    MERCURY = (3.303e23, 2.4397e6)
    EARTH = (5.976e24, 6.37814e6)

    def __init__(self, mass: float, radius: float) -> None:
        self.mass = mass
        self.radius = radius

    @property
    def gravity(self) -> float:
        return 6.673e-11 * self.mass / (self.radius * self.radius)


for c in Color:
    print(c, c.name, c.value, c.describe(), repr(c))
print(Color(2), Color["BLUE"], Color.RED == Color.RED, Color.RED is Color.GREEN, len(Color))
try:
    Color(9)
except ValueError as e:
    print(e)
counts: dict[Color, int] = {c: 0 for c in Color}
for x in [1, 3, 3, 2, 3]:
    counts[Color(x)] += 1
print([(c.name, n) for c, n in counts.items()])
tasks: list[tuple[Priority, str]] = [(Priority.LOW, "nap"), (Priority.HIGH, "ship"), (Priority.MEDIUM, "test")]
for prio, name in sorted(tasks, reverse=True):
    print(prio.name, int(prio), name)
print(Priority.HIGH > Priority.LOW, Priority.LOW + 1, Priority.MEDIUM == 5, max(Priority).name)
print(sum(Priority), Priority(5), str(Priority.HIGH), f"{Priority.LOW}")
for p in Planet:
    print(p.name, f"{p.gravity:.2f}")
