"""Cuts a template into text, {{ expressions }} and {% statements %}."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum, auto
from typing import Iterator

from ..errors import TemplateSyntaxError


class Kind(Enum):
    TEXT = auto()
    PRINT = auto()          # {{
    PRINT_END = auto()
    BLOCK = auto()          # {%
    BLOCK_END = auto()
    NAME = auto()
    STRING = auto()
    NUMBER = auto()
    OPERATOR = auto()
    END = auto()


@dataclass(frozen=True, slots=True)
class Token:
    kind: Kind
    value: str
    line: int

    def __str__(self) -> str:
        if self.kind is Kind.END:
            return "the end of the template"
        return repr(self.value)


_OPEN = re.compile(r"\{\{-?|\{%-?|\{#")
_INSIDE = re.compile(r"""
    (?P<space>\s+)
  | (?P<NUMBER>\d+(?:\.\d+)?)
  | (?P<NAME>[A-Za-z_]\w*)
  | (?P<STRING>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')
  | (?P<end>-?(?:\}\}|%\}))
  | (?P<OPERATOR>==|!=|<=|>=|//|\*\*|[-+*/%<>=~|.,:()\[\]{}])
""", re.VERBOSE)
_ESCAPE = re.compile(r"\\(.)")


def _unquote(text: str) -> str:
    return _ESCAPE.sub(lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), text[1:-1])


def tokenize(source: str, name: str) -> Iterator[Token]:
    pos = 0
    line = 1
    strip_next = False
    raw = False
    while pos < len(source):
        found = _OPEN.search(source, pos)
        end = found.start() if found else len(source)
        text = source[pos:end]
        shown = text.lstrip() if strip_next else text
        if found and found.group().endswith("-"):
            shown = shown.rstrip()
        if shown:
            yield Token(Kind.TEXT, shown, line)
        line += text.count("\n")
        if found is None:
            break
        pos = found.end()
        strip_next = False
        if found.group() == "{#":
            close = source.find("#}", pos)
            if close < 0:
                raise TemplateSyntaxError("a comment never ends", path=name, line=line)
            line += source.count("\n", pos, close)
            pos = close + 2
            continue
        block = found.group().startswith("{%")
        yield Token(Kind.BLOCK if block else Kind.PRINT, found.group(), line)
        depth = 0
        while True:
            inner = _INSIDE.match(source, pos)
            if inner is None:
                what = repr(source[pos]) if pos < len(source) else "the end of the template"
                raise TemplateSyntaxError(f"unexpected {what}", path=name, line=line)
            kind, value = inner.lastgroup, inner.group()
            if kind == "end" and depth and value == "}}":      # {{ {"a": {}}["a"] }}
                kind, value = "OPERATOR", "}"
                pos += 1
            else:
                pos = inner.end()
            if kind == "space":
                line += value.count("\n")
            elif kind == "end":
                if value.endswith("%}") is not block:
                    raise TemplateSyntaxError(f"unexpected {value!r}", path=name, line=line)
                strip_next = value.startswith("-")
                yield Token(Kind.BLOCK_END if block else Kind.PRINT_END, value, line)
                break
            else:
                depth += {"{": 1, "}": -1}.get(value, 0)
                yield Token(Kind[kind], _unquote(value) if kind == "STRING" else value, line)
    yield Token(Kind.END, "", line)
