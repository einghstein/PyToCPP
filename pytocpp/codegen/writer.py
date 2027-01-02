"""Output buffer and the small value object that expression emission returns."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Iterator

from ..types import Type

INDENT = "    "

# C++ operator precedence, higher binds tighter.
P_COMMA = 1
P_ASSIGN = 2
P_COND = 2
P_OR = 3
P_AND = 4
P_EQ = 8
P_REL = 9
P_ADD = 12
P_MUL = 13
P_UNARY = 15
P_PRIMARY = 16


@dataclass(frozen=True)
class Ex:
    """A piece of C++ that computes a value.

    ``ty`` is the Python type whose C++ spelling is the static type of ``code``.
    ``raw`` marks literals whose C++ type is a builtin one (``5`` is an ``int``,
    ``"x"`` a ``const char*``); they convert implicitly but must be wrapped where
    C++ would deduce the type.  ``native``: see ranges.py.  ``void`` marks calls that return nothing.
    ``meta`` describes a raw C++ callable to dynamic callers (py::FuncMeta).
    ``boxed`` is a class with all its optional arguments, for dynamic callers.
    ``bound`` is a method of an object as a py::Func that knows both.
    ``held`` is the ``x`` of a receiver ``py::keep(x)->``.
    """

    code: str
    ty: Type
    prec: int = P_PRIMARY
    raw: bool = False
    native: bool = False    # raw, but no constant: an int variable, or made of some
    void: bool = False
    meta: str = ""
    boxed: str = ""         # the code to use inside a py::Any, when it differs
    bound: str = ""
    held: str = ""

    def paren(self, minimum: int) -> str:
        """The code, parenthesised when it binds looser than ``minimum``."""
        return f"({self.code})" if self.prec < minimum else self.code

    def with_type(self, ty: Type) -> "Ex":
        return replace(self, ty=ty)


class Writer:
    """Lines of C++ with an indentation level."""

    def __init__(self, depth: int = 0) -> None:
        self.lines: list[str] = []
        self.depth = depth

    def line(self, text: str = "") -> None:
        """Append text; embedded newlines are indented relative to this level."""
        for part in text.split("\n"):
            self.lines.append(INDENT * self.depth + part if part else "")

    def blank(self) -> None:
        """Separate from what came before, unless a block just opened."""
        if self.lines and self.lines[-1] and not self.lines[-1].endswith("{"):
            self.lines.append("")

    def extend(self, lines: list[str]) -> None:
        """Append already formatted lines, indenting them to this level."""
        for text in lines:
            self.line(text)

    @contextmanager
    def indent(self) -> Iterator[None]:
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1

    @contextmanager
    def block(self, header: str, tail: str = "}") -> Iterator[None]:
        """``header {`` ... ``tail``."""
        self.line(f"{header} {{" if header else "{")
        with self.indent():
            yield
        while self.lines and not self.lines[-1]:
            self.lines.pop()
        self.line(tail)

    def text(self) -> str:
        return "\n".join(self.lines)


def join_code(header: str, body: list[str], tail: str) -> str:
    """``header``, the indented body lines and ``tail`` as one multi-line string."""
    inner = [INDENT + line if line else "" for line in body]
    return "\n".join([header, *inner, tail])
