"""isinstance() with the abstract classes of collections.abc."""
from collections import Counter, OrderedDict, deque
from collections.abc import (Callable, Collection, Container, Hashable, Iterable, Iterator, Mapping,
                             MutableMapping, MutableSequence, MutableSet, Reversible, Sequence, Set, Sized)
from dataclasses import dataclass
from typing import Any


class Bag:
    def __init__(self) -> None:
        self.items = [1]

    def __iter__(self):
        return iter(self.items)


class Room(Sequence[int]):
    def __len__(self) -> int:
        return 2

    def __getitem__(self, i: int) -> int:
        if i >= 2:
            raise IndexError(i)
        return i


class Table(Mapping[str, int]):
    def __getitem__(self, key: str) -> int:
        return len(key)

    def __iter__(self) -> Iterator[str]:
        return iter(["a", "bb"])

    def __len__(self) -> int:
        return 2


class Adder:
    def __call__(self, a: int) -> int:
        return a + 1


@dataclass
class Plain:
    x: int = 0


@dataclass(frozen=True)
class Frozen:
    x: int = 0


def numbers():
    yield 1


def names(v: Any) -> str:
    out = []
    if isinstance(v, Iterable): out.append("Iterable")
    if isinstance(v, Iterator): out.append("Iterator")
    if isinstance(v, Sized): out.append("Sized")
    if isinstance(v, Container): out.append("Container")
    if isinstance(v, Collection): out.append("Collection")
    if isinstance(v, Reversible): out.append("Reversible")
    if isinstance(v, Sequence): out.append("Sequence")
    if isinstance(v, MutableSequence): out.append("MutableSequence")
    if isinstance(v, Mapping): out.append("Mapping")
    if isinstance(v, MutableMapping): out.append("MutableMapping")
    if isinstance(v, Set): out.append("Set")
    if isinstance(v, MutableSet): out.append("MutableSet")
    if isinstance(v, Hashable): out.append("Hashable")
    if isinstance(v, Callable): out.append("Callable")
    return " ".join(out)


values: list[Any] = [None, 1, 2.5, True, "text", b"raw", bytearray(b"x"), [1], (1, 2), {1}, frozenset({1}), {"a": 1},
                     range(3), deque([1]), Counter("a"), OrderedDict(), iter([1]), numbers(), len, lambda x: x,
                     Bag(), Room(), Table(), Adder(), Plain(), Frozen(), {"a": 1}.keys(), {"a": 1}.items(),
                     {"a": 1}.values(), enumerate([1]), zip([1], [2]), map(str, [1]), reversed([1])]
for v in values:
    print(values.index(v), "->", names(v))
word, row, table = "abc", [1, 2], Table()
print(isinstance(word, Sequence), isinstance(row, Mapping), isinstance(table, Mapping), isinstance(table, Sequence),
      isinstance(Room(), (Mapping, Sequence)), isinstance(row, (str, Sequence)))


def walk(value: Any) -> int:
    if isinstance(value, str):
        return 1
    if isinstance(value, Mapping):
        return sum(walk(k) + walk(v) for k, v in value.items())
    if isinstance(value, Iterable):
        return sum(walk(v) for v in value)
    return 1


print(walk({"a": [1, 2, (3, "xyz")], "b": {"c": None}}), walk(Table()), walk(Room()), walk(Bag()))
