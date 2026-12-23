from contextlib import contextmanager
from typing import Iterator

events: list[str] = []


class Resource:
    opened: int = 0

    def __init__(self, name: str) -> None:
        self.name = name
        self.closed = False

    def __enter__(self) -> "Resource":
        Resource.opened += 1
        events.append("open " + self.name)
        return self

    def __exit__(self, *exc: object) -> None:
        Resource.opened -= 1
        self.closed = True
        events.append("close " + self.name)


@contextmanager
def section(title: str) -> Iterator[int]:
    print("<" + title + ">")
    try:
        yield len(title)
    finally:
        print("</" + title + ">")


with Resource("db") as db:
    with Resource("file") as f:
        print(Resource.opened, db.name, f.name)
    print(Resource.opened, f.closed, db.closed)
print(Resource.opened, db.closed)

try:
    with Resource("net"):
        raise OSError("unreachable")
except OSError as e:
    print("error:", e)

with section("body") as size:
    print("size", size)
try:
    with section("failing"):
        raise RuntimeError("inside")
except RuntimeError as e:
    print("caught", e)
for event in events:
    print(event)
