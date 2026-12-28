"""Source texts, places in them, and the errors that point there."""
from __future__ import annotations

from bisect import bisect_right
from typing import ClassVar, NamedTuple, Optional


class Span(NamedTuple):
    start: int
    end: int

    def to(self, other: Span) -> Span:
        return Span(min(self.start, other.start), max(self.end, other.end))


NOWHERE = Span(0, 0)


class Source:
    """A text with a name, that knows its lines."""

    def __init__(self, name: str, text: str) -> None:
        self.name = name
        self.text = text
        self._starts = [0] + [i + 1 for i, c in enumerate(text) if c == "\n"]

    def position(self, offset: int) -> tuple[int, int]:
        """Line and column, both counted from 1."""
        line = bisect_right(self._starts, offset)
        return line, offset - self._starts[line - 1] + 1

    def line(self, number: int) -> str:
        start = self._starts[number - 1]
        end = self.text.find("\n", start)
        return self.text[start:] if end < 0 else self.text[start:end]

    def excerpt(self, span: Span) -> str:
        """The line with the place marked under it."""
        number, column = self.position(span.start)
        text = self.line(number)
        width = max(1, min(span.end - span.start, len(text) - column + 1))
        gutter = f"{number:>4} | "
        return f"{gutter}{text}\n{' ' * (len(gutter) - 2)}| {' ' * (column - 1)}{'^' * width}"


class Problem(Exception):
    """Anything that is wrong with a program."""

    title: ClassVar[str] = "error"

    def __init__(self, message: str, span: Span = NOWHERE, source: Optional[Source] = None, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.span = span
        self.source = source
        self.hint = hint

    def located(self, source: Source) -> Problem:
        """The same problem, in ``source`` unless it already knows where it is."""
        if self.source is None:
            self.source = source
        return self

    def report(self) -> str:
        lines = [f"{self.title}: {self.message}"]
        if self.source is not None:
            line, column = self.source.position(self.span.start)
            lines.append(f"  at {self.source.name}:{line}:{column}")
            lines.append(self.source.excerpt(self.span))
        if self.hint:
            lines.append(f"  hint: {self.hint}")
        return "\n".join(lines)


class SyntaxProblem(Problem):
    title = "syntax error"


class NameProblem(Problem):
    title = "name error"


class RuntimeProblem(Problem):
    """An error while a program runs; ``kind`` is what the program sees when it catches it."""

    title = "runtime error"

    def __init__(self, kind: str, message: str, span: Span = NOWHERE, source: Optional[Source] = None) -> None:
        super().__init__(message, span, source)
        self.kind = kind
        self.trace: list[str] = []

    def report(self) -> str:
        shown = super().report()
        if len(self.trace) > 1:
            shown += "\n  called from:"
            for name, group in _runs(self.trace[1:]):
                shown += f"\n    {name}" + (f" ({group} times)" if group > 1 else "")
        return shown


def _runs(names: list[str]) -> list[tuple[str, int]]:
    """["f", "f", "main"] as [("f", 2), ("main", 1)]"""
    result: list[tuple[str, int]] = []
    for name in names:
        if result and result[-1][0] == name:
            result[-1] = (name, result[-1][1] + 1)
        else:
            result.append((name, 1))
    return result
