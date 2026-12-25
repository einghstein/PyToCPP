"""An Enum class as a parameter."""
from enum import Enum, IntEnum


class Color(Enum):
    RED = 1
    BLUE = 2


class Size(IntEnum):
    S = 1
    L = 3


def names(kind) -> list[str]:
    return [m.name for m in kind]


def listing(kind: type[Enum]) -> str:
    return ", ".join(m.name.lower() for m in kind)


def parse(kind, text):
    return kind[text.upper()]


print(names(Color))
print(listing(Color), listing(Size))
print(parse(Color, "red"), parse(Size, "l"))
