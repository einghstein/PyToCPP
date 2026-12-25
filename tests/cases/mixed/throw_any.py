"""generator.throw() with exceptions kept in values of unknown type."""
from typing import Any, Generator


class Stop(Exception):
    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


def worker(name: str) -> Generator[int, Any, str]:
    done = 0
    while True:
        try:
            got = yield done
            done += got or 0
        except Stop as stop:
            if stop.why == "end":
                return f"{name} ended at {done}"
            done = -1


class Event:
    def __init__(self, value: Any = None, ok: bool = True) -> None:
        self.value = value
        self.ok = ok


def feed(events: list[Event]) -> None:
    body = worker("w")
    print("start", next(body))
    for event in events:
        try:
            print(body.send(event.value) if event.ok else body.throw(event.value))
        except StopIteration as stop:
            print("stop", stop.value)
            break
        except KeyError as e:
            print("lost", e)
            break


feed([Event(3), Event(4), Event(Stop("again"), False), Event(5), Event(Stop("end"), False), Event(1)])
feed([Event(1), Event(KeyError("k"), False)])
for wrong in (5, "text"):
    body = worker("x")
    next(body)
    held: Any = wrong
    try:
        body.throw(held)
    except TypeError as e:
        print(e)
