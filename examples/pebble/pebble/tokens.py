"""The words of the language."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Any

from .source import Span


class Kind(Enum):
    NAME = auto()
    KEYWORD = auto()
    INT = auto()
    FLOAT = auto()
    STRING = auto()
    TEMPLATE = auto()       # "a {b} c": value is a list of texts and places
    SYMBOL = auto()
    NEWLINE = auto()
    END = auto()

    @property
    def shown(self) -> str:
        return {Kind.NEWLINE: "end of line", Kind.END: "end of file"}.get(self, self.name.lower())


KEYWORDS = frozenset("""
    let const fn return if elif else while for in break continue true false nil and or not
    record import as try catch throw
""".split())

# After one of these, or after a value, a new line ends the statement.
_ENDS = {")", "]", "}", "return", "break", "continue", "true", "false", "nil"}


@dataclass(frozen=True, slots=True)
class Token:
    kind: Kind
    text: str
    span: Span
    value: Any = None

    def is_(self, *texts: str) -> bool:
        return self.kind in (Kind.SYMBOL, Kind.KEYWORD) and self.text in texts

    @property
    def ends_statement(self) -> bool:
        if self.kind in (Kind.SYMBOL, Kind.KEYWORD):
            return self.text in _ENDS
        return self.kind not in (Kind.NEWLINE, Kind.END)

    def __str__(self) -> str:
        if self.kind in (Kind.NEWLINE, Kind.END):
            return self.kind.shown
        return f"'{self.text}'"


@dataclass(frozen=True)
class Comment:
    text: str
    span: Span
    alone: bool             # the only thing on its line
