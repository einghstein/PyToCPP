"""Which tasks to run, and in what order."""
from __future__ import annotations

import difflib
import fnmatch
from graphlib import CycleError, TopologicalSorter
from typing import Callable, Iterable, Iterator

from .config import Project
from .errors import CycleFound, UnknownTask


def select(project: Project, patterns: Iterable[str]) -> list[str]:
    """Task names for patterns like "docs.*", in the order they were asked for."""
    chosen: dict[str, None] = {}
    for pattern in patterns:
        found = fnmatch.filter(project.tasks, pattern)
        if not found:
            raise UnknownTask(pattern, difflib.get_close_matches(pattern, project.tasks, n=2))
        chosen.update(dict.fromkeys(found))
    return list(chosen)


def closure(project: Project, names: Iterable[str]) -> dict[str, set[str]]:
    """The named tasks and all they need."""
    graph: dict[str, set[str]] = {}
    waiting = list(names)
    while waiting:
        name = waiting.pop()
        if name in graph:
            continue
        task = project[name]
        needed: set[str] = set()
        for pattern in task.needs:
            found = [n for n in fnmatch.filter(project.tasks, pattern) if n != name or "*" not in pattern]
            if not found:
                raise UnknownTask(pattern, difflib.get_close_matches(pattern, project.tasks, n=1))
            needed.update(found)
        graph[name] = needed
        waiting.extend(sorted(needed))
    return graph


def sorter(graph: dict[str, set[str]]) -> TopologicalSorter[str]:
    result = TopologicalSorter(graph)
    try:
        result.prepare()
    except CycleError as e:
        raise CycleFound(e.args[1]) from None
    return result


def waves(graph: dict[str, set[str]]) -> Iterator[list[str]]:
    """Groups of tasks that can run at the same time."""
    order = sorter(graph)
    while order.is_active():
        ready = sorted(order.get_ready())
        yield ready
        order.done(*ready)


def draw(graph: dict[str, set[str]], name: str, label: Callable[[str], str] = str) -> Iterator[str]:
    """The task and what it needs, as a tree of lines; known branches are not repeated."""
    seen: set[str] = set()

    def branch(node: str, prefix: str, last: bool, top: bool) -> Iterator[str]:
        joint = "" if top else ("`-- " if last else "|-- ")
        again = node in seen and bool(graph[node])
        yield f"{prefix}{joint}{label(node)}{' (see above)' if again else ''}"
        if again:
            return
        seen.add(node)
        deeper = prefix if top else prefix + ("    " if last else "|   ")
        children = sorted(graph[node])
        for i, child in enumerate(children):
            yield from branch(child, deeper, i == len(children) - 1, False)

    yield from branch(name, "", True, True)
