"""graphlib: an order in which everything comes after what it depends on."""
from __future__ import annotations

from typing import Any, Iterable, Iterator, Optional


class CycleError(ValueError):
    pass


class _Node:
    def __init__(self, node: Any) -> None:
        self.node = node
        self.waits = 0                                        # predecessors that are not done
        self.state = 0                                        # 0 waiting, 1 handed out, 2 done
        self.successors: list[Any] = []


class TopologicalSorter:
    def __init__(self, graph: Any = None) -> None:
        self._nodes: dict[Any, _Node] = {}
        self._ready: list[Any] = []
        self._prepared = False
        self._passed = 0
        self._finished = 0
        if graph is not None:
            for node, predecessors in graph.items():
                self.add(node, *predecessors)

    def _node(self, node: Any) -> _Node:
        found = self._nodes.get(node)
        if found is None:
            found = self._nodes[node] = _Node(node)
        return found

    def add(self, node: Any, *predecessors: Any) -> None:
        if self._prepared:
            raise ValueError("Nodes cannot be added after a call to prepare()")
        info = self._node(node)
        info.waits += len(predecessors)
        for p in predecessors:
            self._node(p).successors.append(node)

    def prepare(self) -> None:
        if self._prepared:
            raise ValueError("cannot prepare() more than once")
        self._prepared = True
        self._ready = [i.node for i in self._nodes.values() if i.waits == 0]
        cycle = self._find_cycle()
        if cycle:
            raise CycleError("nodes are in a cycle", cycle)

    def get_ready(self) -> tuple[Any, ...]:
        self._check()
        result = tuple(self._ready)
        for node in result:
            self._nodes[node].state = 1
        self._ready.clear()
        self._passed += len(result)
        return result

    def is_active(self) -> bool:
        self._check()
        return self._finished < self._passed or bool(self._ready)

    def __bool__(self) -> bool:
        return self.is_active()

    def _check(self) -> None:
        if not self._prepared:
            raise ValueError("prepare() must be called first")

    def done(self, *nodes: Any) -> None:
        self._check()
        for node in nodes:
            info = self._nodes.get(node)
            if info is None:
                raise ValueError(f"node {node!r} was not added using add()")
            if info.state == 0:
                raise ValueError(f"node {node!r} was not passed out (still not ready)")
            if info.state == 2:
                raise ValueError(f"node {node!r} was already marked done")
            info.state = 2
            for successor in info.successors:
                other = self._nodes[successor]
                other.waits -= 1
                if other.waits == 0:
                    self._ready.append(successor)
            self._finished += 1

    def _find_cycle(self) -> list[Any]:
        """Depth first, with a stack of its own; [] when there is no cycle."""
        stack: list[Any] = []
        waiting: list[Iterator[Any]] = []
        seen: set[Any] = set()
        place: dict[Any, int] = {}                            # where a node is on the stack
        for start in self._nodes:
            if start in seen:
                continue
            node: Any = start
            while True:
                if node in seen:
                    if node in place:
                        return stack[place[node]:] + [node]
                else:
                    seen.add(node)
                    waiting.append(iter(self._nodes[node].successors))
                    place[node] = len(stack)
                    stack.append(node)
                found = False
                while stack:
                    for node in waiting[-1]:
                        found = True
                        break
                    if found:
                        break
                    del place[stack.pop()]
                    waiting.pop()
                if not found:
                    break
        return []

    def static_order(self) -> Iterator[Any]:
        self.prepare()
        while self.is_active():
            nodes = self.get_ready()
            yield from nodes
            self.done(*nodes)
