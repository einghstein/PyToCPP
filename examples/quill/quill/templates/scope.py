"""Names and attributes, the way templates see them."""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from typing import Any, Iterator, Sequence


class Undefined:
    """The value of a name nobody has set: empty, false, and has a name for messages."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __bool__(self) -> bool:
        return False

    def __str__(self) -> str:
        return ""

    def __iter__(self) -> Iterator[Any]:
        return iter(())

    def __len__(self) -> int:
        return 0

    def __repr__(self) -> str:
        return f"Undefined({self.name!r})"


class Scope:
    """A chain of dictionaries; assignments go to the innermost."""

    def __init__(self, parent: Scope | None = None, values: dict[str, Any] | None = None) -> None:
        self.parent = parent
        self.values = values if values is not None else {}

    def __setitem__(self, name: str, value: Any) -> None:
        self.values[name] = value

    def __contains__(self, name: str) -> bool:
        return name in self.values or self.parent is not None and name in self.parent

    def get(self, name: str) -> Any:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.values:
                return scope.values[name]
            scope = scope.parent
        return Undefined(name)

    @contextmanager
    def nested(self) -> Iterator[Scope]:
        """New names inside of a block vanish at its end."""
        saved = self.values
        outer = Scope(self.parent, saved)
        self.parent, self.values = outer, {}
        try:
            yield self
        finally:
            self.parent, self.values = outer.parent, saved


class LoopInfo:
    """`loop` inside of {% for %}."""

    def __init__(self, items: Sequence[Any]) -> None:
        self._items = items
        self.index0 = -1
        self.length = len(items)

    def __iter__(self) -> Iterator[Any]:
        for item in self._items:
            self.index0 += 1
            yield item

    @property
    def index(self) -> int:
        return self.index0 + 1

    @property
    def first(self) -> bool:
        return self.index0 == 0

    @property
    def last(self) -> bool:
        return self.index0 == self.length - 1

    @property
    def previtem(self) -> Any:
        return self._items[self.index0 - 1] if self.index0 > 0 else Undefined("previtem")

    def cycle(self, *values: Any) -> Any:
        return values[self.index0 % len(values)]


def lookup(target: Any, name: str) -> Any:
    """`target.name` in a template: a key of a dictionary or an attribute."""
    if isinstance(target, Mapping):
        if name in target:
            return target[name]
        return {"items": target.items, "keys": target.keys, "values": target.values}.get(name, Undefined(name))
    if name.startswith("_"):
        return Undefined(name)
    return getattr(target, name, Undefined(name))
