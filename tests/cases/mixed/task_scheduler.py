"""A tiny plugin-style task scheduler with dependency resolution and reports."""
from __future__ import annotations
import itertools
import operator
from abc import ABC, abstractmethod
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum, auto
from functools import partial, reduce, total_ordering
from typing import Any, Callable, ClassVar, Iterable, Iterator, Optional

class Status(Enum):
    PENDING = auto()
    RUNNING = auto()
    DONE = auto()
    FAILED = auto()
    SKIPPED = auto()

    @property
    def final(self) -> bool:
        return self in (Status.DONE, Status.FAILED, Status.SKIPPED)

    def __str__(self) -> str:
        return self.name.lower()

class SchedulerError(Exception):
    pass

class CycleError(SchedulerError):
    def __init__(self, path: list[str]):
        super().__init__(" -> ".join(path))
        self.path = path

@total_ordering
@dataclass(eq=False)
class Task(ABC):
    name: str
    needs: tuple[str, ...] = ()
    priority: int = 0
    status: Status = field(default=Status.PENDING, init=False)
    result: Any = field(default=None, init=False)
    _ids: ClassVar[Iterator[int]] = itertools.count(1)

    def __post_init__(self) -> None:
        self.id = next(Task._ids)

    @abstractmethod
    def run(self, inputs: dict[str, Any]) -> Any: ...

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Task):
            return NotImplemented
        return self.id == other.id

    def __lt__(self, other: Task) -> bool:
        return (-self.priority, self.id) < (-other.priority, other.id)

    def __hash__(self) -> int:
        return hash(self.id)

class Compute(Task):
    def __init__(self, name: str, func: Callable[..., Any], *needs: str, priority: int = 0) -> None:
        super().__init__(name, needs, priority)
        self.func = func

    def run(self, inputs: dict[str, Any]) -> Any:
        return self.func(*[inputs[n] for n in self.needs])

class Retry(Compute):
    def __init__(self, name, func, *needs, times=3, priority=0):
        super().__init__(name, func, *needs, priority=priority)
        self.times = times
        self.tried = 0

    def run(self, inputs):
        last = None
        for attempt in range(1, self.times + 1):
            self.tried = attempt
            try:
                return super().run(inputs)
            except ValueError as error:
                last = error
        raise SchedulerError(f"{self.name}: gave up after {self.tried} tries") from last

class Scheduler:
    registry: ClassVar[dict[str, type]] = {}

    def __init__(self) -> None:
        self.tasks: dict[str, Task] = {}
        self.log: list[str] = []
        self.hooks: defaultdict[Status, list[Callable[[Task], None]]] = defaultdict(list)
        self._depth = 0

    def add(self, *tasks: Task) -> Scheduler:
        for t in tasks:
            if t.name in self.tasks:
                raise SchedulerError(f"duplicate task {t.name!r}")
            self.tasks[t.name] = t
        return self

    def on(self, status: Status) -> Callable[[Callable[[Task], None]], Callable[[Task], None]]:
        def register(func: Callable[[Task], None]) -> Callable[[Task], None]:
            self.hooks[status].append(func)
            return func
        return register

    @contextmanager
    def section(self, title: str) -> Iterator[int]:
        self.note(f"[{title}")
        self._depth += 1
        try:
            yield self._depth
        finally:
            self._depth -= 1
            self.note(f"{title}]")

    def note(self, text: str) -> None:
        self.log.append("  " * self._depth + text)

    def order(self) -> list[Task]:
        done: set[str] = set()
        out: list[Task] = []
        path: list[str] = []
        def visit(name: str) -> None:
            if name in done:
                return
            if name in path:
                raise CycleError(path[path.index(name):] + [name])
            if name not in self.tasks:
                raise SchedulerError(f"unknown task {name!r}")
            path.append(name)
            for need in sorted(self.tasks[name].needs, key=lambda n: self.tasks[n] if n in self.tasks else self.tasks[name]):
                visit(need)
            path.pop()
            done.add(name)
            out.append(self.tasks[name])
        for task in sorted(self.tasks.values()):
            visit(task.name)
        return out

    def run(self) -> dict[str, Any]:
        results: dict[str, Any] = {}
        with self.section("run") as depth:
            for task in self.order():
                if any(self.tasks[n].status is not Status.DONE for n in task.needs):
                    self._finish(task, Status.SKIPPED)
                    continue
                task.status = Status.RUNNING
                try:
                    task.result = results[task.name] = task.run(results)
                except (ValueError, ZeroDivisionError, SchedulerError) as e:
                    cause = f" (because {e.__cause__!r})" if e.__cause__ else ""
                    self.note(f"{task.name}: {type(e).__name__}: {e}{cause}")
                    self._finish(task, Status.FAILED)
                else:
                    self._finish(task, Status.DONE)
        return results

    def _finish(self, task: Task, status: Status) -> None:
        task.status = status
        assert status.final
        for hook in self.hooks[status]:
            hook(task)

def flaky(limit: int) -> Callable[[], str]:
    calls = 0
    def func() -> str:
        nonlocal calls
        calls += 1
        if calls < limit:
            raise ValueError(f"try {calls}")
        return "ok after " + str(calls)
    return func

def main() -> None:
    s = Scheduler()
    timeline: deque[str] = deque(maxlen=4)

    @s.on(Status.DONE)
    def remember(task: Task) -> None:
        timeline.append(task.name)

    s.on(Status.FAILED)(lambda t: s.note(f"! {t.name}"))
    s.on(Status.SKIPPED)(lambda t: s.note(f"~ {t.name}"))
    s.add(
        Compute("load", lambda: list(range(10)), priority=1),
        Compute("square", lambda xs: [x * x for x in xs], "load"),
        Compute("evens", partial(filter_by, lambda x: x % 2 == 0), "square"),
        Compute("total", sum, "evens"),
        Compute("product", lambda xs: reduce(operator.mul, [x for x in xs if x], 1), "square"),
        Compute("ratio", lambda a, b: a / b, "total", "product"),
        Compute("broken", lambda xs: xs[0] // 0, "load", priority=5),
        Compute("after", str, "broken"),
        Retry("flaky", flaky(3)),
        Retry("hopeless", flaky(9), times=2, priority=2),
    )
    results = s.run()
    for name, value in sorted(results.items()):
        print(f"{name:>8} = {value if not isinstance(value, float) else format(value, '.3e')}")
    print(*s.log, sep="\n")
    print(Counter(str(t.status) for t in s.tasks.values()).most_common(), list(timeline))
    groups = itertools.groupby(sorted(s.tasks.values(), key=lambda t: t.status.value), key=lambda t: t.status)
    print({str(k): [t.name for t in g] for k, g in groups})
    print(s.tasks["load"] < s.tasks["square"], s.tasks["load"] == s.tasks["load"], s.tasks["load"] >= s.tasks["broken"], max(s.tasks.values()).name)
    for bad in (["a:b", "b:c", "c:a"], ["x:y"], ["d:", "d:"]):
        try:
            Scheduler().add(*(Compute(a, abs, *b.split()) for a, _, b in (t.partition(":") for t in bad))).order()
        except CycleError as e:
            print("cycle", e.path, e)
        except SchedulerError as e:
            print("error", e)

def filter_by(test: Callable[[int], bool], xs: Iterable[int]) -> list[int]:
    return [x for x in xs if test(x)]

if __name__ == "__main__":
    main()
