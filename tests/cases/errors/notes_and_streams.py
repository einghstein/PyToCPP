# stdin: añbcd\nsecond\nthird\nlast
"""Notes on exceptions, and the standard streams as context managers."""
import sys
from typing import Any


class Broken(Exception):
    def __init__(self, message: str, *, line: int = 0) -> None:
        super().__init__(message)
        self.line = line


def show(e: Any) -> None:
    print(type(e).__name__, e, hasattr(e, "__notes__"), getattr(e, "__notes__", []))


for kind in (ValueError, Broken):
    try:
        try:
            raise kind("bad")
        except Exception as e:
            show(e)
            e.add_note("first")
            e.add_note("second")
            raise
    except Exception as e:
        show(e)
        for note in getattr(e, "__notes__", []):
            print("  " + note)


def text(source: Any) -> str:
    with source as f:
        return f.read(3) + "|" + f.readline(2) + "|" + f.readline() + "|" + f.read()


print(sys.stdin.closed, repr(text(sys.stdin)), sys.stdin.closed)
for read in (lambda: input(), lambda: sys.stdin.read(), lambda: sys.stdin.readline()):
    try:
        print(repr(read()))
    except (ValueError, EOFError) as e:
        print(type(e).__name__, e)


def report(path: str | None) -> None:
    out: Any = sys.stdout if path is None else open(path, "w")
    with out as f:
        f.write("report\n")


report(None)
try:
    print("closed now")
except ValueError as e:
    print("ValueError", e, sys.stdout.closed, file=sys.stderr)
