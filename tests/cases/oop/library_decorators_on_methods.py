"""Decorators of library modules that are written in Python, on methods."""
import contextlib
from contextlib import contextmanager
from typing import Iterator


class Door:
    def __init__(self) -> None:
        self.log: list[str] = []

    @contextmanager
    def opened(self, who: str = "nobody") -> Iterator[int]:
        self.log.append(f"open for {who}")
        try:
            yield len(self.log)
        finally:
            self.log.append("closed")

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        with self.opened("the lock"):
            yield


door = Door()
with door.opened("Ann") as number:
    print(number, door.log)
with door.locked():
    print(door.log)
print(door.log)
