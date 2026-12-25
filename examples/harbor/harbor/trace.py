"""What happened, for people and for tests."""
from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Any, Callable, Iterator, TextIO

from .units import clock


@dataclass(frozen=True, slots=True)
class Entry:
    time: float
    topic: str
    text: str

    def __str__(self) -> str:
        return f"{clock(self.time)}  {self.topic:<8} {self.text}"


Listener = Callable[[Entry], None]


class Trace:
    def __init__(self) -> None:
        self.entries: list[Entry] = []
        self._listeners: dict[str, list[Listener]] = {}

    def on(self, topic: str, listener: Listener | None = None) -> Any:
        """Use as a method or as a decorator."""
        if listener is None:
            def decorate(func: Listener) -> Listener:
                self.on(topic, func)
                return func
            return decorate
        self._listeners.setdefault(topic, []).append(listener)
        return listener

    def note(self, time: float, topic: str, text: str) -> None:
        entry = Entry(time, topic, text)
        self.entries.append(entry)
        for name in (topic, "*"):
            for listener in self._listeners.get(name, ()):
                listener(entry)

    @contextmanager
    def printing(self, out: TextIO, *topics: str) -> Iterator[None]:
        """Shows entries while the block runs."""
        def show(entry: Entry) -> None:
            print(entry, file=out)

        for topic in topics or ("*",):
            self.on(topic, show)
        try:
            yield
        finally:
            for listeners in self._listeners.values():
                if show in listeners:
                    listeners.remove(show)

    def topics(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for e in self.entries:
            found[e.topic] = found.get(e.topic, 0) + 1
        return dict(sorted(found.items(), key=lambda item: (-item[1], item[0])))

    def dump(self, out: TextIO) -> None:
        for entry in self.entries:
            out.write(json.dumps(asdict(entry)) + "\n")
