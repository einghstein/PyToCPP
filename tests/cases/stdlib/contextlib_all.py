"""contextlib, and programs that replace sys.stdout."""
from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
from contextlib import closing, contextmanager, nullcontext, redirect_stderr, redirect_stdout, suppress
from sys import stdout as real
from typing import Any


@contextlib.contextmanager
def tag(name: str):
    print(f"<{name}>")
    try:
        yield name.upper()
    finally:
        print(f"</{name}>")


@contextmanager
def quiet():
    with redirect_stdout(io.StringIO()) as hidden:
        yield hidden


def number(text: str) -> int:
    with suppress(ValueError, KeyError):
        return int(text)
    return -1


with tag("p") as p:
    print(p)
print(number("12"), number("x"))
with contextlib.suppress(OSError) as nothing:
    print(nothing)
    os.remove("/no/such/file")
    print("not reached")
try:
    with suppress(KeyError):
        [][1]
except IndexError as e:
    print("IndexError", e)
found = "before"
with suppress(ZeroDivisionError):
    found = "inside"
    found = str(1 // 0)
print(found)


class Tap:
    def __init__(self) -> None:
        self.drops = 0

    def close(self) -> None:
        print("closed after", self.drops)


with closing(Tap()) as tap:
    tap.drops += 3
for target in (None, "given"):
    with nullcontext(target) as got:
        print(got)
with (closing(Tap()) if number("5") > 9 else nullcontext(7)) as either:
    print(either)

out = io.StringIO()
with redirect_stdout(out) as same:
    print("into the text", 1, sep="|")
    sys.stdout.write("written\n")
    print("to the real one", file=real)
    print("this too", file=sys.__stdout__)
    with redirect_stdout(io.StringIO()) as inner:
        print("deeper")
    print("back", inner.getvalue().strip())
    print("plain", file=sys.stdout, end="!\n", flush=True)
print(same is out, repr(out.getvalue()))
with quiet() as hidden:
    print("not shown")
print(len(hidden.getvalue()))
errors = io.StringIO()
with redirect_stderr(errors):
    print("oops", file=sys.stderr)
    sys.stderr.write("again\n")
print(repr(errors.getvalue()))


class Tee:
    """Shows everything and keeps it."""

    def __init__(self, stream: Any) -> None:
        self.stream = stream
        self.kept: list[str] = []

    def write(self, text: str) -> int:
        self.kept.append(text)
        return self.stream.write(text.upper())

    def flush(self) -> None:
        self.stream.flush()


tee = Tee(sys.stdout)
old = sys.stdout
sys.stdout = tee
print("tee", 5)
old.write("straight\n")
sys.stdout = old
print(tee.kept)
try:
    with redirect_stdout(io.StringIO()):
        raise RuntimeError("inside")
except RuntimeError as e:
    print("still printing:", e)
with tempfile.TemporaryDirectory() as folder:
    name = os.path.join(folder, "log.txt")
    with open(name, "w") as f, redirect_stdout(f):
        print("in the file")
    print(open(name).read(), end="")


def shout(stdout: Any, text: str) -> None:
    print(text, file=stdout)                                  # a variable that is only called stdout


mine = io.StringIO()
shout(mine, "mine")
print(repr(mine.getvalue()))
