"""Enum classes as values: arguments, items, attributes."""
import enum
from dataclasses import dataclass
from enum import Enum, Flag, IntEnum, StrEnum, auto


class Color(Enum):
    RED = 1
    BLUE = 2
    CRIMSON = 1


class Mode(StrEnum):
    FAST = auto()
    SLOW = auto()


class Perm(Flag):
    R = auto()
    W = auto()


class Level(IntEnum):
    LOW = 1
    HIGH = 5


@dataclass
class Option:
    name: str
    type: object = str
    choices: object = None

    def convert(self, text: str) -> object:
        value = self.type(int(text) if text.isdigit() else text)
        if self.choices is not None and value not in self.choices:
            raise ValueError(f"{value!r} not in {[c.name for c in self.choices]}")
        return value


options = [Option("color", Color, Color), Option("mode", Mode), Option("level", Level, [Level.HIGH]), Option("n", int)]
for option, text in zip(options, ["2", "fast", "1", "7"]):
    try:
        print(option.name, option.convert(text), option.type, option.type.__name__)
    except ValueError as e:
        print("ValueError:", e)
kinds = {"color": Color, "mode": Mode, "perm": Perm, "level": Level}
for name, kind in kinds.items():
    print(name, kind, len(kind), [m.value for m in kind], list(kind.__members__), bool(kind), kind.__name__)
kind = kinds["color"]
print(kind["RED"], kind.BLUE, kind.CRIMSON is Color.RED, kind(2) is Color.BLUE, Color.RED in kind, 5 in kind)
print(kind is Color, kind == Color, kind != Level, isinstance(Color.RED, kind), isinstance(3, kind))
print(hasattr(kind, "RED"), hasattr(kind, "GREEN"), getattr(kind, "GREEN", "no"))
for bad in (lambda: kind(9), lambda: kind["GREEN"], lambda: kind.GREEN, lambda: kind()):
    try:
        print(bad())
    except (ValueError, KeyError, AttributeError, TypeError) as e:
        print(type(e).__name__, e)
print({Color: "c", Mode: "m"}[kind], type(Color.RED) is kind, sorted(k.__name__ for k in kinds.values()))
print(list(map(Color, [1, 2])), [Color(n) for n in (1, 2)], list(Color), max(Level))
