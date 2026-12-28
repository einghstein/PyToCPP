"""Text to tokens."""
from __future__ import annotations

import re
from typing import Iterator, Union

from .source import Source, Span, SyntaxProblem
from .tokens import KEYWORDS, Comment, Kind, Token

_PATTERN = re.compile(r"""
    (?P<space>[ \t\r]+)
  | (?P<comment>\#[^\n]*)
  | (?P<newline>\n)
  | (?P<float>\d[\d_]*\.\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)
  | (?P<hex>0x[0-9a-fA-F]+)
  | (?P<int>\d[\d_]*)
  | (?P<name>[^\W\d]\w*)
  | (?P<string>")
  | (?P<symbol>\*\*|\|>|=>|\.\.=|\.\.|==|!=|<=|>=|//|[-+*/%]=|[-+*/%<>=(){}\[\],.:;?])
""", re.VERBOSE)

MOST = 9223372036854775807                      # numbers have 64 bits
_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "{": "{", "}": "}", "0": "\0"}

Part = Union[str, Span]


class Lexer:
    """Tokens of ``source`` between two places; comments are collected aside."""

    def __init__(self, source: Source, start: int = 0, end: int = -1) -> None:
        self.source = source
        self.at = start
        self.end = len(source.text) if end < 0 else end
        self.comments: list[Comment] = []

    def fail(self, message: str, start: int, end: int, hint: str = "") -> SyntaxProblem:
        return SyntaxProblem(message, Span(start, end), self.source, hint)

    def __iter__(self) -> Iterator[Token]:
        text = self.source.text
        depth: list[str] = []
        last: Token | None = None
        while self.at < self.end:
            match = _PATTERN.match(text, self.at, self.end)
            if match is None:
                c = text[self.at]
                raise self.fail(f"unexpected character {c!r}", self.at, self.at + 1,
                                "use double quotes for text" if c == "'" else "")
            start, self.at = match.span()
            token: Token
            match match.lastgroup:
                case "space":
                    continue
                case "comment":
                    alone = not text[text.rfind("\n", 0, start) + 1:start].strip()
                    self.comments.append(Comment(match[0][1:].strip(), Span(start, self.at), alone))
                    continue
                case "newline":
                    if last is None or not last.ends_statement or (depth and depth[-1] != "{"):
                        continue
                    token = Token(Kind.NEWLINE, "\n", Span(start, self.at))
                case "int":
                    token = self.number(match[0].replace("_", ""), 10, start)
                case "hex":
                    token = self.number(match[0], 16, start)
                case "float":
                    token = Token(Kind.FLOAT, match[0], Span(start, self.at), float(match[0].replace("_", "")))
                case "string":
                    token = self.string(start)
                case "name":
                    kind = Kind.KEYWORD if match[0] in KEYWORDS else Kind.NAME
                    token = Token(kind, match[0], Span(start, self.at))
                case _:
                    token = Token(Kind.SYMBOL, match[0], Span(start, self.at))
                    if token.text in "([{":
                        depth.append(token.text)
                    elif token.text in ")]}":
                        if not depth or depth.pop() + token.text not in ("()", "[]", "{}"):
                            raise self.fail(f"'{token.text}' has no matching bracket", start, self.at)
            yield token
            last = token
        place = Span(self.end, self.end)
        if last is not None and last.ends_statement:
            yield Token(Kind.NEWLINE, "", place)
        yield Token(Kind.END, "", place)

    def number(self, digits: str, base: int, start: int) -> Token:
        try:
            value = int(digits, base)
        except OverflowError:
            value = -1                                        # translated to C++, int() has the same limit
        if not 0 <= value <= MOST:
            raise self.fail("this number is too large", start, self.at, "write 1e20 for a float")
        return Token(Kind.INT, self.source.text[start:self.at], Span(start, self.at), value)

    def string(self, start: int) -> Token:
        """The rest of a text; `{...}` in it is an expression."""
        text = self.source.text
        parts: list[Part] = []
        piece: list[str] = []
        while True:
            if self.at >= self.end or text[self.at] == "\n":
                raise self.fail("this text has no end", start, self.at, 'add a closing "')
            c = text[self.at]
            self.at += 1
            if c == '"':
                break
            if c == "\\":
                escape = text[self.at:self.at + 1]
                if escape == "u":
                    piece.append(self.code_point())
                    continue
                if escape not in _ESCAPES or not escape:
                    raise self.fail(f"unknown escape '\\{escape}'", self.at - 1, self.at + 1)
                piece.append(_ESCAPES[escape])
                self.at += 1
            elif c == "{":
                if piece:
                    parts.append("".join(piece))
                    piece.clear()
                parts.append(self.hole(self.at))
            else:
                piece.append(c)
        if piece:
            parts.append("".join(piece))
        span = Span(start, self.at)
        if all(isinstance(p, str) for p in parts):
            return Token(Kind.STRING, text[start:self.at], span, "".join(p for p in parts if isinstance(p, str)))
        return Token(Kind.TEMPLATE, text[start:self.at], span, parts)

    def code_point(self) -> str:
        r"""\u{1F600}"""
        found = re.compile(r"u\{([0-9a-fA-F]{1,6})\}").match(self.source.text, self.at)
        if found is None or int(found[1], 16) > 0x10FFFF:
            raise self.fail("write a code point as \\u{E9}", self.at - 1, self.at + 1)
        self.at = found.end()
        return chr(int(found[1], 16))

    def hole(self, start: int) -> Span:
        """The place of the expression between { and }."""
        text, depth, quoted = self.source.text, 1, False
        while self.at < self.end and text[self.at] != "\n":
            c = text[self.at]
            self.at += 1
            if c == '"':
                quoted = not quoted
            elif not quoted and c == "{":
                depth += 1
            elif not quoted and c == "}":
                depth -= 1
                if depth == 0:
                    if not text[start:self.at - 1].strip():
                        raise self.fail("nothing between { and }", start - 1, self.at, "write \\{ for a brace")
                    return Span(start, self.at - 1)
        raise self.fail("'{' without '}' in a text", start - 1, start, "write \\{ for a brace")
