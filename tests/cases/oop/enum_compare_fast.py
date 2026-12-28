"""Members compared with members, with plain values and through variables of any type."""
from enum import Enum, IntEnum, StrEnum


class Op(IntEnum):
    LOAD = 1
    STORE = 2
    PUT = 2  # another name for STORE
    ADD = 3


class Level(IntEnum):
    LOW = 1
    HIGH = 3


class Color(StrEnum):
    RED = "red"
    ROT = "red"
    BLUE = "blue"


class Mixed(str, Enum):
    RED = "red"
    TWO = "2"


class Backwards(IntEnum):
    """Its own order, which sorted() and max() must use as well."""
    ONE = 1
    TWO = 2
    THREE = 3

    def __lt__(self, other: int) -> bool:
        return int(self) > int(other)


class Longest(StrEnum):
    A = "a"
    BBB = "bbb"
    CC = "cc"

    def __lt__(self, other: str) -> bool:
        return len(self) > len(other)


def name(op) -> str:
    if op == Op.LOAD:
        return "load"
    elif op == Op.PUT:
        return "store"
    elif Op.ADD == op:
        return "add"
    elif op != Color.RED and op == Color.BLUE:
        return "blue"
    elif op == Mixed.RED:
        return "red"
    return "?"


def main() -> None:
    things = [Op.LOAD, Op.STORE, Op.PUT, Op.ADD, Level.LOW, Level.HIGH, Color.RED, Color.ROT, Color.BLUE,
              Mixed.RED, Mixed.TWO, 1, 2, 3, 4, 1.0, 2.5, True, False, None, "red", "blue", "2", (1,), [2]]
    print([name(thing) for thing in things])
    for thing in things:
        print(repr(thing), thing == Op.LOAD, Op.STORE == thing, thing != Op.ADD, thing == Level.LOW, thing == Color.ROT,
              Mixed.RED == thing, thing != Mixed.TWO)
    print(Op.STORE == Op.PUT, Op.LOAD == Op.ADD, Op.LOAD != Op.ADD, Color.RED == Color.ROT, Color.RED != Color.BLUE)
    first: Op | None = None
    second: Op | None = Op.ADD
    print(first == second, first == Op.LOAD, second == Op.ADD, first == None, things.count(Op.LOAD), things.index(Op.ADD))
    print(sorted(Backwards), max(Backwards), min(Backwards), Backwards.ONE < Backwards.TWO, Backwards.ONE < 2)
    print(Backwards.ONE <= Backwards.TWO, Backwards.ONE > Backwards.TWO, sorted([Backwards.TWO, Backwards.ONE], reverse=True))
    mixed: list = [Backwards.ONE, Backwards.THREE, 2]
    print([[(a < b, a <= b, a > b, a >= b) for a in mixed] for b in mixed], 2 > Backwards.ONE, 2 < Backwards.ONE)
    print(sorted(Longest), min(Longest), Longest.A < Longest.CC)


if __name__ == "__main__":
    main()
