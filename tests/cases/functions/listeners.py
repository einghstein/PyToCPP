"""Listeners: functions and bound methods that are kept in lists and removed again."""
from typing import Callable


class Bus:
    def __init__(self) -> None:
        self.listeners: list[Callable[[str], None]] = []

    def add(self, f: Callable[[str], None]) -> None:
        if f not in self.listeners:
            self.listeners.append(f)

    def remove(self, f: Callable[[str], None]) -> None:
        self.listeners.remove(f)

    def send(self, text: str) -> None:
        for f in list(self.listeners):
            f(text)


class Panel:
    def __init__(self, name: str) -> None:
        self.name = name

    def show(self, text: str) -> None:
        print(self.name, text)

    def once(self, text: str) -> None:
        print(self.name, "once", text)
        bus.remove(self.once)


def log(text: str) -> None:
    print("log", text)


bus = Bus()
a, b = Panel("a"), Panel("b")
for f in (a.show, b.show, a.show, log, log, a.once):
    bus.add(f)
print(len(bus.listeners))
bus.send("1")
bus.send("2")
bus.remove(a.show)
bus.remove(log)
bus.send("3")
try:
    bus.remove(log)
except ValueError as e:
    print("ValueError", e)
print(b.show in bus.listeners, a.show in bus.listeners, bus.listeners.index(b.show), bus.listeners.count(b.show))


def local() -> None:
    def hear(text: str) -> None:
        print("local", text)

    bus.add(hear)
    bus.add(hear)
    bus.send("4")
    bus.remove(hear)
    print(len(bus.listeners), hear is hear, hear == hear)


local()
