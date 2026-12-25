"""The roads of the port and the shortest ways on them."""
from __future__ import annotations

import heapq
import math
from collections import defaultdict
from functools import lru_cache
from typing import Iterator, Mapping, NamedTuple


class Point(NamedTuple):
    x: float
    y: float

    def __sub__(self, other: "Point") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


class NoWay(LookupError):
    def __init__(self, start: str, goal: str) -> None:
        super().__init__(f"no road from {start} to {goal}")
        self.start, self.goal = start, goal


class RoadMap:
    def __init__(self, places: Mapping[str, Point]) -> None:
        self.places = dict(places)
        self._roads: defaultdict[str, dict[str, float]] = defaultdict(dict)
        self.closed: set[frozenset[str]] = set()
        self.way = lru_cache(maxsize=None)(self._find)

    def road(self, a: str, b: str, *more: str, oneway: bool = False) -> RoadMap:
        """A road through several places; returns the map, so that calls can be chained."""
        for one, two in zip((a, b, *more), (b, *more)):
            for place in (one, two):
                if place not in self.places:
                    raise KeyError(place)
            length = self.places[one] - self.places[two]
            self._roads[one][two] = length
            if not oneway:
                self._roads[two][one] = length
        return self

    def close(self, a: str, b: str) -> None:
        self.closed.add(frozenset({a, b}))
        self.way.cache_clear()

    def __getitem__(self, place: str) -> Iterator[tuple[str, float]]:
        return ((to, length) for to, length in self._roads[place].items()
                if frozenset({place, to}) not in self.closed)

    def __contains__(self, place: object) -> bool:
        return place in self.places

    def _find(self, start: str, goal: str) -> tuple[float, tuple[str, ...]]:
        """A*: the straight line is never longer than the way that is left."""
        best = {start: 0.0}
        before: dict[str, str] = {}
        queue = [(self.places[start] - self.places[goal], start)]
        done = set()
        while queue:
            _, place = heapq.heappop(queue)
            if place == goal:
                way = [goal]
                while way[-1] != start:
                    way.append(before[way[-1]])
                return best[goal], tuple(reversed(way))
            if place in done:
                continue
            done.add(place)
            for to, length in self[place]:
                total = best[place] + length
                if total < best.get(to, math.inf):
                    best[to], before[to] = total, place
                    heapq.heappush(queue, (total + (self.places[to] - self.places[goal]), to))
        raise NoWay(start, goal)

    def distance(self, start: str, goal: str) -> float:
        return self.way(start, goal)[0]
