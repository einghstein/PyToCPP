"""A small discrete-event kernel.

Processes are generators.  They yield events and go on when the event has happened:

    def ship(env, berth):
        with berth.request() as place:
            yield place
            yield env.timeout(30)
"""
from __future__ import annotations

import heapq
from collections import deque
from itertools import count
from typing import Any, Callable, Generator, Generic, Iterable, Optional, TypeVar

T = TypeVar("T")
ProcessBody = Generator["Event", Any, Any]

URGENT, NORMAL, LATE = range(3)


class SimulationError(Exception):
    """The simulation was used in a wrong way."""


class Interrupt(Exception):
    """Thrown into a process that another one interrupts."""

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


class Event:
    """Something that happens once, with a value."""

    def __init__(self, env: Environment) -> None:
        self.env = env
        self.callbacks: Optional[list[Callable[[Event], None]]] = []
        self.value: Any = None
        self.ok = True
        self.triggered = False

    @property
    def processed(self) -> bool:
        return self.callbacks is None

    def succeed(self, value: Any = None, priority: int = NORMAL) -> Event:
        if self.triggered:
            raise SimulationError(f"{self!r} has already happened")
        self.triggered = True
        self.value = value
        self.env.schedule(self, 0.0, priority)
        return self

    def fail(self, error: Exception) -> Event:
        if self.triggered:
            raise SimulationError(f"{self!r} has already happened")
        self.triggered = True
        self.ok = False
        self.value = error
        self.env.schedule(self, 0.0, NORMAL)
        return self

    def when_done(self, callback: Callable[[Event], None]) -> None:
        if self.callbacks is None:
            callback(self)
        else:
            self.callbacks.append(callback)

    def __and__(self, other: Event) -> AllOf:
        return AllOf(self.env, [self, other])

    def __or__(self, other: Event) -> AnyOf:
        return AnyOf(self.env, [self, other])

    def __repr__(self) -> str:
        state = "processed" if self.processed else "triggered" if self.triggered else "waiting"
        return f"<{type(self).__name__} {state}>"


class Timeout(Event):
    def __init__(self, env: Environment, delay: float, value: Any = None) -> None:
        if delay < 0:
            raise ValueError(f"negative delay {delay}")
        super().__init__(env)
        self.delay = delay
        self.triggered = True
        self.value = value
        env.schedule(self, delay, NORMAL)


class Condition(Event):
    """Happens when enough of several events have happened."""

    def __init__(self, env: Environment, events: Iterable[Event]) -> None:
        super().__init__(env)
        self.events = list(events)
        self.done: dict[Event, Any] = {}
        if not self.events:
            self.succeed(self.done)
        for event in self.events:
            event.when_done(self._check)

    def enough(self) -> bool:
        raise NotImplementedError

    def _check(self, event: Event) -> None:
        if self.triggered:
            return
        if not event.ok:
            self.fail(event.value)
            return
        self.done[event] = event.value
        if self.enough():
            self.succeed(dict(self.done))


class AllOf(Condition):
    def enough(self) -> bool:
        return len(self.done) == len(self.events)


class AnyOf(Condition):
    def enough(self) -> bool:
        return len(self.done) > 0


class Process(Event):
    """Runs a generator; the event happens when the generator returns."""

    def __init__(self, env: Environment, body: ProcessBody, name: str) -> None:
        super().__init__(env)
        self.body = body
        self.name = name
        self.target: Optional[Event] = None
        start = Event(env)
        start.when_done(self._resume)
        start.succeed(priority=URGENT)

    @property
    def is_alive(self) -> bool:
        return not self.triggered

    def interrupt(self, cause: str) -> None:
        if self.triggered:
            raise SimulationError(f"process {self.name} has ended and cannot be interrupted")
        if self.target is not None and self.target.callbacks is not None:
            self.target.callbacks.remove(self._resume)
        wake = Event(self.env)
        wake.when_done(self._resume)
        wake.fail(Interrupt(cause))

    def _resume(self, event: Event) -> None:
        self.env.active = self
        try:
            if event.ok:
                target = self.body.send(event.value)
            else:
                target = self.body.throw(event.value)
        except StopIteration as stop:
            self.target = None
            self.succeed(stop.value)
        except Interrupt as unhandled:
            self.target = None
            self.fail(SimulationError(f"process {self.name} did not handle {unhandled.cause!r}"))
        else:
            self.target = target
            target.when_done(self._resume)
        finally:
            self.env.active = None

    def __repr__(self) -> str:
        return f"<Process {self.name}>"


class Environment:
    """The clock and the queue of events."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start
        self.active: Optional[Process] = None
        self.steps = 0
        self._queue: list[tuple[float, int, int, Event]] = []
        self._ids = count()

    def __len__(self) -> int:
        return len(self._queue)

    def schedule(self, event: Event, delay: float, priority: int) -> None:
        heapq.heappush(self._queue, (self.now + delay, priority, next(self._ids), event))

    def event(self) -> Event:
        return Event(self)

    def timeout(self, delay: float, value: Any = None) -> Timeout:
        return Timeout(self, delay, value)

    def process(self, body: ProcessBody, name: str = "process") -> Process:
        return Process(self, body, name)

    def all_of(self, events: Iterable[Event]) -> AllOf:
        return AllOf(self, events)

    def any_of(self, events: Iterable[Event]) -> AnyOf:
        return AnyOf(self, events)

    def peek(self) -> float:
        return self._queue[0][0] if self._queue else float("inf")

    def step(self) -> None:
        self.now, _, _, event = heapq.heappop(self._queue)
        callbacks, event.callbacks = event.callbacks, None
        self.steps += 1
        assert callbacks is not None
        for callback in callbacks:
            callback(event)
        if not event.ok and not callbacks:
            raise event.value

    def run(self, until: float | Event | None = None) -> Any:
        if isinstance(until, Event):
            while not until.processed:
                if not self._queue:
                    raise SimulationError("nothing left to do before the awaited event")
                self.step()
            if not until.ok:
                raise until.value
            return until.value
        limit = float("inf") if until is None else until
        while self._queue and self.peek() <= limit:
            self.step()
        if until is not None:
            self.now = limit
        return None


class Request(Event):
    """A place in a resource; leaving the `with` block gives it back."""

    def __init__(self, resource: Resource, priority: int = 0) -> None:
        super().__init__(resource.env)
        self.resource = resource
        self.priority = priority
        self.since = resource.env.now
        self.order = next(resource.tickets)

    def __lt__(self, other: Request) -> bool:
        return (self.priority, self.order) < (other.priority, other.order)

    def __enter__(self) -> Request:
        return self

    def __exit__(self, kind: Any, error: Any, trace: Any) -> None:
        self.resource.release(self)


class Resource:
    """A number of equal places; who comes first is served first within a priority."""

    def __init__(self, env: Environment, capacity: int, name: str = "resource") -> None:
        if capacity < 1:
            raise ValueError(f"{name}: capacity must be at least 1, not {capacity}")
        self.env = env
        self.capacity = capacity
        self.name = name
        self.tickets = count(1)
        self.users: list[Request] = []
        self.waiting: list[Request] = []
        self.busy_time = 0.0
        self.wait_time = 0.0
        self.served = 0
        self._changed = env.now

    @property
    def in_use(self) -> int:
        return len(self.users)

    def request(self, priority: int = 0) -> Request:
        wanted = Request(self, priority)
        heapq.heappush(self.waiting, wanted)
        self._serve()
        return wanted

    def release(self, request: Request) -> None:
        self._account()
        if request in self.users:
            self.users.remove(request)
        elif request in self.waiting:
            self.waiting.remove(request)
            heapq.heapify(self.waiting)
        self._serve()

    def utilization(self) -> float:
        self._account()
        return self.busy_time / (self.capacity * self.env.now) if self.env.now else 0.0

    def _account(self) -> None:
        self.busy_time += len(self.users) * (self.env.now - self._changed)
        self._changed = self.env.now

    def _serve(self) -> None:
        self._account()
        while self.waiting and len(self.users) < self.capacity:
            lucky = heapq.heappop(self.waiting)
            self.users.append(lucky)
            self.served += 1
            self.wait_time += self.env.now - lucky.since
            lucky.succeed()


class Store(Generic[T]):
    """A queue between processes, with an optional limit."""

    def __init__(self, env: Environment, limit: int | None = None) -> None:
        self.env = env
        self.limit = limit
        self.items: deque[T] = deque()
        self._getters: deque[Event] = deque()
        self._putters: deque[tuple[Event, T]] = deque()

    def __len__(self) -> int:
        return len(self.items)

    def put(self, item: T) -> Event:
        done = Event(self.env)
        self._putters.append((done, item))
        self._match()
        return done

    def get(self) -> Event:
        ready = Event(self.env)
        self._getters.append(ready)
        self._match()
        return ready

    def _match(self) -> None:
        moved = True
        while moved:
            moved = False
            if self._putters and (self.limit is None or len(self.items) < self.limit):
                done, item = self._putters.popleft()
                self.items.append(item)
                done.succeed()
                moved = True
            if self._getters and self.items:
                self._getters.popleft().succeed(self.items.popleft())
                moved = True
