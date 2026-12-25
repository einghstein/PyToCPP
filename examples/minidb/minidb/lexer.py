"""SQL text -> tokens."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum, auto
from typing import Iterator

from .errors import SqlSyntaxError

KEYWORDS = frozenset("""
    ALL AND AS ASC BEGIN BETWEEN BY CASE COMMIT CREATE CROSS DEFAULT DELETE DESC DISTINCT DROP ELSE
    END EXISTS EXPLAIN FALSE FROM GROUP HAVING IF IN INDEX INNER INSERT INTO IS JOIN KEY LEFT LIKE
    LIMIT NOT NULL OFFSET ON OR ORDER OUTER PRIMARY ROLLBACK SELECT SET TABLE THEN TRUE UNIQUE
    UPDATE VALUES WHEN WHERE
""".split())


class TokenKind(Enum):
    KEYWORD = auto()
    NAME = auto()
    NUMBER = auto()
    STRING = auto()
    OPERATOR = auto()
    END = auto()


@dataclass(frozen=True, slots=True)
class Token:
    kind: TokenKind
    text: str
    position: int

    def is_keyword(self, *words: str) -> bool:
        return self.kind is TokenKind.KEYWORD and self.text in words

    def __str__(self) -> str:
        return "end of input" if self.kind is TokenKind.END else repr(self.text)


_TOKEN = re.compile(r"""
    (?P<space>   \s+ | --[^\n]* )
  | (?P<number>  \d+ (?: \.\d+ )? (?: [eE][+-]?\d+ )? | \.\d+ )
  | (?P<string>  ' (?: [^'] | '' )* ' )
  | (?P<name>    [A-Za-z_]\w* )
  | (?P<quoted>  " [^"]+ " )
  | (?P<operator> <> | != | <= | >= | \|\| | [-+*/%=<>(),.;] )
""", re.VERBOSE)


def tokenize(sql: str) -> Iterator[Token]:
    position = 0
    while position < len(sql):
        match = _TOKEN.match(sql, position)
        if match is None:
            raise SqlSyntaxError(f"unexpected character {sql[position]!r}", sql, position)
        text = match.group()
        kind = match.lastgroup
        if kind == "name":
            if (word := text.upper()) in KEYWORDS:
                yield Token(TokenKind.KEYWORD, word, position)
            else:
                yield Token(TokenKind.NAME, text.lower(), position)
        elif kind == "quoted":
            yield Token(TokenKind.NAME, text[1:-1], position)
        elif kind == "string":
            yield Token(TokenKind.STRING, text[1:-1].replace("''", "'"), position)
        elif kind == "number":
            yield Token(TokenKind.NUMBER, text, position)
        elif kind == "operator":
            yield Token(TokenKind.OPERATOR, "<>" if text == "!=" else text, position)
        position = match.end()
    yield Token(TokenKind.END, "", len(sql))
