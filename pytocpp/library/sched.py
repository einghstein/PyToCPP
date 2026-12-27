"""sched: functions that are called at a certain time."""
from __future__ import annotations

import heapq
import time
from itertools import count
from typing import Any, Callable, NamedTuple, Optional


class Event(NamedTuple):
    time: Any
    priority: Any
    sequence: int
    action: Any
    argument: Any
    kwargs: Any


class scheduler:
    def __init__(self, timefunc: Callable[[], Any] = time.monotonic, delayfunc: Callable[[Any], Any] = time.sleep) -> None:
        self._queue: list[tuple[Any, Any, int, Event]] = []
        self._numbers = count()
        self.timefunc = timefunc
        self.delayfunc = delayfunc

    def enterabs(self, time: Any, priority: Any, action: Any, argument: Any = (), kwargs: Any = None) -> Event:
        event = Event(time, priority, next(self._numbers), action, argument, {} if kwargs is None else kwargs)
        heapq.heappush(self._queue, (time, priority, event.sequence, event))
        return event

    def enter(self, delay: Any, priority: Any, action: Any, argument: Any = (), kwargs: Any = None) -> Event:
        return self.enterabs(self.timefunc() + delay, priority, action, argument, kwargs)

    def cancel(self, event: Event) -> None:
        for i, entry in enumerate(self._queue):
            if entry[2] == event.sequence:
                del self._queue[i]
                heapq.heapify(self._queue)
                return
        raise ValueError("list.remove(x): x not in list")

    def empty(self) -> bool:
        return not self._queue

    def run(self, blocking: bool = True) -> Optional[Any]:
        while self._queue:
            now = self.timefunc()
            event = self._queue[0][3]
            if event.time > now:
                if not blocking:
                    return event.time - now
                self.delayfunc(event.time - now)
            else:
                heapq.heappop(self._queue)
                event.action(*event.argument, **event.kwargs)
                self.delayfunc(0)
        return None

    @property
    def queue(self) -> list[Event]:
        return [entry[3] for entry in sorted(self._queue, key=lambda e: e[:3])]
