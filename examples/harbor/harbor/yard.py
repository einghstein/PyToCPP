"""The storage yard: blocks of stacks, where only the top container can be taken."""
from __future__ import annotations

from abc import ABC, abstractmethod
from itertools import chain, groupby
from operator import attrgetter
from typing import Iterator, Optional

from .model import Container, Kind, Needs, Spot


class YardFull(Exception):
    pass


class Block(ABC):
    """Some bays next to each other. Subclasses decide what may stand there."""

    kinds: tuple[Kind, ...] = tuple(Kind)

    def __init__(self, name: str, bays: int, height: int) -> None:
        self.name = name
        self.height = height
        self.stacks: list[list[Container]] = [[] for _ in range(bays)]

    def __len__(self) -> int:
        return sum(map(len, self.stacks))

    def __iter__(self) -> Iterator[Container]:
        return chain.from_iterable(self.stacks)

    @property
    def capacity(self) -> int:
        return len(self.stacks) * self.height

    @abstractmethod
    def score(self, bay: int, container: Container) -> Optional[float]:
        """How well a container fits on a stack (less is better), or None."""

    def best(self, container: Container) -> Optional[tuple[float, int]]:
        if container.kind not in self.kinds:
            return None
        fits = [(score, bay) for bay, stack in enumerate(self.stacks)
                if len(stack) < self.height and (score := self.score(bay, container)) is not None]
        return min(fits, default=None)

    def put(self, container: Container, bay: int) -> Spot:
        stack = self.stacks[bay]
        if len(stack) >= self.height:
            raise YardFull(f"stack {self.name}{bay:02d} is full")
        stack.append(container)
        container.spot = Spot(self.name, bay, len(stack))
        container.moves += 1
        return container.spot

    def draw(self) -> list[str]:
        rows = []
        for tier in reversed(range(self.height)):
            cells = (stack[tier].kind.letter if tier < len(stack) else "." for stack in self.stacks)
            rows.append("".join(cells))
        return rows


class DryBlock(Block):
    kinds = (Kind.DRY,)

    def score(self, bay: int, container: Container) -> Optional[float]:
        return len(self.stacks[bay]) + bay / 100


class ReeferBlock(Block):
    """Only the lowest containers reach a socket."""

    kinds = (Kind.REEFER, Kind.DRY)
    sockets = 2

    def score(self, bay: int, container: Container) -> Optional[float]:
        level = len(self.stacks[bay])
        if Needs.POWER in container.needs:
            return float(level) if level < self.sockets else None
        return 50.0 + level if level >= self.sockets else None


class HazardBlock(Block):
    """Dangerous goods stand alone, with an empty bay on both sides."""

    kinds = (Kind.HAZARD,)

    def score(self, bay: int, container: Container) -> Optional[float]:
        near = self.stacks[max(0, bay - 1):bay + 2]
        return None if any(near) else float(bay)


BLOCKS: dict[str, type[Block]] = {"dry": DryBlock, "reefer": ReeferBlock, "hazard": HazardBlock}


class Yard:
    def __init__(self, blocks: list[Block]) -> None:
        self.blocks = {b.name: b for b in blocks}
        self.index: dict[str, Container] = {}
        self.reshuffles = 0

    def __len__(self) -> int:
        return len(self.index)

    @property
    def fill(self) -> float:
        return len(self) / sum(b.capacity for b in self.blocks.values())

    def store(self, container: Container) -> Spot:
        options = [(*found, block.name) for block in self.blocks.values()
                   if (found := block.best(container)) is not None]
        if not options:
            raise YardFull(f"no place for {container.number} ({container.kind.value})")
        _, bay, name = min(options)
        self.index[container.number] = container
        return self.blocks[name].put(container, bay)

    def take(self, number: str) -> tuple[Container, int]:
        """Takes a container out; those above it have to be moved first."""
        try:
            container = self.index.pop(number)
        except KeyError:
            raise KeyError(f"container {number} is not in the yard") from None
        assert container.spot is not None
        block, bay = self.blocks[container.spot.block], container.spot.bay
        stack = block.stacks[bay]
        above = stack[container.spot.tier:]
        del stack[container.spot.tier - 1:]
        for other in reversed(above):
            del self.index[other.number]
            try:
                self.store(other)
            except YardFull:                                  # back to where it was
                self.index[other.number] = other
                block.put(other, bay)
        self.reshuffles += len(above)
        container.spot = None
        return container, len(above)

    def by_kind(self) -> dict[str, int]:
        kind = attrgetter("kind.value")
        return {k: len(list(group)) for k, group in groupby(sorted(self.index.values(), key=kind), kind)}
