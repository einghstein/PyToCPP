# expect-error: an enum whose members are also int values cannot have its own __eq__
from enum import IntEnum


class Size(IntEnum):
    SMALL = 1
    LARGE = 11

    def __eq__(self, other: object) -> bool:
        return isinstance(other, int) and int(self) % 10 == other % 10

    def __hash__(self) -> int:
        return int(self) % 10


print(Size.SMALL == Size.LARGE, sorted([Size.LARGE, Size.SMALL]))
