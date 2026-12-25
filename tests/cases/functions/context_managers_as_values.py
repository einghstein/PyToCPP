"""@contextmanager functions that are not called by `with` itself."""
from contextlib import contextmanager
from typing import Any, Iterator


class Writer:
    def __init__(self) -> None:
        self.lines: list[str] = []

    @contextmanager
    def element(self, name: str, **attributes: str) -> Iterator[int]:
        self.lines.append(f"<{name}{''.join(f' {k}={v}' for k, v in attributes.items())}>")
        try:
            yield len(self.lines)
        finally:
            self.lines.append(f"</{name}>")


@contextmanager
def quiet(kind: type[Exception] = ValueError) -> Iterator[str]:
    try:
        yield "inside"
    except kind as e:
        print("swallowed", type(e).__name__, e)


@contextmanager
def broken(times: int) -> Iterator[None]:
    for _ in range(times):
        yield


def dynamic(w: Any) -> None:
    with w.element("a", href="x") as n, w.element("b"):
        w.lines.append(f"text {n}")
    maker = w.element
    with maker("i") as n:
        print(n)
    with getattr(w, "element")("u"):
        pass


w = Writer()
dynamic(w)
print(w.lines)
manager = quiet()
print(type(manager).__name__)
with manager as text:
    print(text)
    raise ValueError("no")
makers = [quiet, lambda: quiet(KeyError)]
for make in makers:
    try:
        with make() as text:
            raise KeyError("k")
    except KeyError as e:
        print("got", e)
with w.element("direct") as n:
    print(n)
for n in (0, 1, 2):
    try:
        with broken(n):
            print("body", n)
    except RuntimeError as e:
        print("RuntimeError:", e)
chosen = broken(1) if len(w.lines) > 3 else quiet()
with chosen:
    print("chosen")
try:
    with quiet():
        raise StopIteration("mine")
except (StopIteration, RuntimeError) as e:
    print(type(e).__name__, e)
