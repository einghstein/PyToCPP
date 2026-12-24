"""Generic containers, protocols and type parameters in a small simulation."""
from __future__ import annotations
import heapq
import itertools
from abc import ABC, abstractmethod
from collections import OrderedDict, deque
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, ClassVar, Generic, Protocol, Self, TypeVar, overload

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")
type Pair[A, B] = tuple[A, B]


class Comparable(Protocol):
    def __lt__(self, other: Any) -> bool: ...


class Stack[X]:
    def __init__(self, items: Iterable[X] = ()) -> None:
        self._items: list[X] = list(items)

    def push(self, item: X) -> Self:
        self._items.append(item)
        return self

    def pop(self) -> X:
        if not self._items:
            raise IndexError("pop from empty Stack")
        return self._items.pop()

    def __len__(self) -> int: return len(self._items)
    def __iter__(self) -> Iterator[X]: return reversed(self._items)
    def __contains__(self, x: object) -> bool: return x in self._items
    def __repr__(self) -> str: return f"{type(self).__name__}({self._items!r})"


class LRU(Generic[K, V]):
    made: ClassVar[int] = 0

    def __init__(self, size: int, load: Callable[[K], V]) -> None:
        self.size, self.load = size, load
        self.data: OrderedDict[K, V] = OrderedDict()
        self.hits = self.misses = 0
        LRU.made += 1

    def __getitem__(self, key: K) -> V:
        if key in self.data:
            self.hits += 1
            self.data.move_to_end(key)
        else:
            self.misses += 1
            self.data[key] = self.load(key)
            if len(self.data) > self.size:
                self.data.popitem(last=False)
        return self.data[key]


@dataclass
class Node(Generic[T]):
    value: T
    left: Node[T] | None = None
    right: Node[T] | None = None
    count: int = 1


class Tree(Generic[T]):
    def __init__(self, key: Callable[[T], Any] = lambda x: x) -> None:
        self.root: Node[T] | None = None
        self.key = key

    def add(self, *values: T) -> Tree[T]:
        for v in values:
            self.root = self._add(self.root, v)
        return self

    def _add(self, node: Node[T] | None, value: T) -> Node[T]:
        if node is None:
            return Node(value)
        a, b = self.key(value), self.key(node.value)
        if a == b:
            node.count += 1
        elif a < b:
            node.left = self._add(node.left, value)
        else:
            node.right = self._add(node.right, value)
        return node

    def __iter__(self) -> Iterator[T]:
        def walk(node: Node[T] | None) -> Iterator[T]:
            if node:
                yield from walk(node.left)
                yield from itertools.repeat(node.value, node.count)
                yield from walk(node.right)
        return walk(self.root)

    @property
    def depth(self) -> int:
        def go(n: Node[T] | None) -> int:
            return 0 if n is None else 1 + max(go(n.left), go(n.right))
        return go(self.root)


class Shape(ABC):
    registry: ClassVar[dict[str, type[Shape]]] = {}

    @abstractmethod
    def area(self) -> float: ...

    @classmethod
    def register(cls, name: str) -> None:
        Shape.registry[name] = cls

    @staticmethod
    def make(name: str, *args: float) -> Shape:
        return Shape.registry[name](*args)


class Square(Shape):
    def __init__(self, a: float) -> None: self.a = a
    def area(self) -> float: return self.a ** 2


class Rect(Shape):
    def __init__(self, a: float, b: float = 2) -> None: self.a, self.b = a, b
    def area(self) -> float: return self.a * self.b


Square.register("square"); Rect.register("rect")


@overload
def first(xs: Sequence[T]) -> T: ...
@overload
def first(xs: Sequence[T], default: T) -> T: ...
def first(xs, default=None):
    return xs[0] if xs else default


def merge(*runs: list[int]) -> Iterator[int]:
    heap = [(run[0], i, 0) for i, run in enumerate(runs) if run]
    heapq.heapify(heap)
    while heap:
        value, i, j = heapq.heappop(heap)
        yield value
        if j + 1 < len(runs[i]):
            heapq.heappush(heap, (runs[i][j + 1], i, j + 1))


def largest(xs: Iterable[Comparable]) -> Comparable:
    it = iter(xs)
    best = next(it)
    for x in it:
        if best < x:
            best = x
    return best


TRACE: list[str] = []


@contextmanager
def step(name: str, *, quiet: bool = False) -> Iterator[Stack[str]]:
    seen: Stack[str] = Stack()
    if not quiet: TRACE.append(f"begin {name}")
    try:
        yield seen
    except IndexError as e:
        TRACE.append(f"{name}: {e}")
    finally:
        TRACE.append(f"end {name} {len(seen)}")


@dataclass(order=True, slots=True)
class Event:
    time: float
    order: int
    action: Callable[[], str] = field(compare=False)


def simulate(count: int) -> list[str]:
    queue: list[Event] = []
    ids = itertools.count(1)
    out: list[str] = []

    def at(time: float, action: Callable[[], str]) -> None:
        heapq.heappush(queue, Event(time, next(ids), action))
    for i in range(count):
        at((i * 7) % 5 + 0.5, lambda i=i: f"job {i}")
    at(1.5, lambda: at(9, lambda: "late") or "spawn")
    while queue:
        e = heapq.heappop(queue)
        out.append(f"{e.time:g}:{e.action()}")
    return out


def grid_path(rows: list[str]) -> Pair[int, str]:
    walls = {(r, c) for r, row in enumerate(rows) for c, ch in enumerate(row) if ch == "#"}
    goal = (len(rows) - 1, len(rows[0]) - 1)
    todo, came = deque([(0, 0)]), {(0, 0): ""}
    while todo:
        r, c = todo.popleft()
        if (r, c) == goal:
            return len(came[r, c]), came[r, c]
        for ch, (dr, dc) in {"D": (1, 0), "R": (0, 1), "U": (-1, 0), "L": (0, -1)}.items():
            p = r + dr, c + dc
            if p not in walls and p not in came and 0 <= p[0] <= goal[0] and 0 <= p[1] <= goal[1]:
                came[p] = came[r, c] + ch
                todo.append(p)
    return -1, ""


def main() -> None:
    s = Stack([1, 2]).push(3)
    words: Stack[str] = Stack()
    words.push("a").push("b")
    print(s, words, len(s), s.pop() + 1, 2 in s, list(s), list(words), "z" in words)
    cache: LRU[int, str] = LRU(2, lambda n: "x" * n)
    print([cache[i] for i in (1, 2, 1, 3, 2, 1)], cache.hits, cache.misses, list(cache.data), LRU.made)
    lengths = LRU[str, int](3, len); print(lengths["four"], lengths["four"] * 2, lengths.hits)
    t = Tree[int]().add(5, 2, 8, 2, 9, 1); names = Tree[str](key=str.lower).add("bob", "Al", "cy", "AL")
    print(list(t), t.depth, sum(t), list(names), names.depth, " ".join(names), t.root and t.root.value)
    print([round(Shape.make(n, *a).area(), 2) for n, a in [("square", (1.5,)), ("rect", (3,)), ("rect", (3, 4))]], sorted(Shape.registry))
    print(first([3, 4]), first("xyz"), first([], 7), first(()), largest([3, 9, 4]), largest(["b", "zz", "a"]), largest([(1, "x"), (1, "y")]))
    print(list(merge([1, 4, 9], [], [2, 3, 10], [4])), simulate(6))
    with step("one") as seen:
        seen.push("x").push("y")
    with step("two", quiet=True) as seen:
        seen.pop()
    print(TRACE, grid_path(["..#.", "#...", "..#.", "...."]), grid_path([".#", "#."]))
    try:
        Shape()  # type: ignore[abstract]
    except TypeError as e:
        print(e)


main()
