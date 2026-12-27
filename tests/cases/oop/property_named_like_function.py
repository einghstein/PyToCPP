"""Properties, with a setter, that share their name with a function or variable of the module."""


class Calendar:
    def __init__(self) -> None:
        self._first = 1
        self._size = 0

    @property
    def first(self) -> int:
        return self._first

    @first.setter
    def first(self, value: int) -> None:
        self._first = value % 7

    @property
    def size(self) -> int:
        return self._size

    @size.setter
    def size(self, value: int) -> None:
        self._size = value + size


def first() -> int:
    return shared.first * 100


size = 40
shared = Calendar()
shared.first = 12
shared.size = 2
shared.size += 1
print(shared.first, first(), shared.size, size)
