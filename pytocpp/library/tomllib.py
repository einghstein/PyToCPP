"""tomllib: reading TOML 1.0.

Errors have the text and the place that Python's own module gives.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Optional

_BLANK = " \t"
_BLANK_LINES = " \t\n"
_BARE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_CONTROL = frozenset([chr(i) for i in range(32) if chr(i) != "\t"] + [chr(127)])
_CONTROL_IN_LINES = frozenset(c for c in _CONTROL if c != "\n")
_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}

_TIME = r"([01][0-9]|2[0-3]):([0-5][0-9]):([0-5][0-9])(?:\.([0-9]{1,6})[0-9]*)?"
_LOCAL_TIME = re.compile(_TIME)
_DATE = re.compile(
    r"([0-9]{4})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])"
    r"(?:[Tt ]" + _TIME + r"(?:([Zz])|([+-])([01][0-9]|2[0-3]):([0-5][0-9]))?)?")
_NUMBER = re.compile(
    r"0(?:x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*|b[01](?:_?[01])*|o[0-7](?:_?[0-7])*)"
    r"|[+-]?(?:0|[1-9](?:_?[0-9])*)((?:\.[0-9](?:_?[0-9])*)?(?:[eE][+-]?[0-9](?:_?[0-9])*)?)")

_Key = tuple[str, ...]


class TOMLDecodeError(ValueError):
    """The document is not valid TOML."""


class _Name:
    """What may still be done with a table."""

    def __init__(self) -> None:
        self.inside: dict[str, _Name] = {}
        self.explicit = False                   # has its own [header]
        self.frozen = False                     # an inline table or array
        self.frozen_inside = False


class _Names:
    def __init__(self) -> None:
        self.top = _Name()
        self.pending: list[_Key] = []

    def of(self, key: _Key) -> _Name:
        name = self.top
        for part in key:
            if part not in name.inside:
                name.inside[part] = _Name()
            name = name.inside[part]
        return name

    def find(self, key: _Key) -> Optional[_Name]:
        name = self.top
        for part in key:
            if part not in name.inside:
                return None
            name = name.inside[part]
        return name

    def forget(self, key: _Key) -> None:
        above = self.find(key[:-1])
        if above is not None:
            above.inside.pop(key[-1], None)

    def is_frozen(self, key: _Key) -> bool:
        name = self.top
        for part in key:
            if part not in name.inside:
                return False
            name = name.inside[part]
            if name.frozen_inside:
                return True
        return bool(key) and name.frozen

    def is_explicit(self, key: _Key) -> bool:
        name = self.find(key)
        return name is not None and bool(key) and name.explicit

    def settle(self) -> None:
        for key in self.pending:
            self.of(key).explicit = True
        self.pending.clear()


def _table(start: dict[str, Any], key: _Key, lists: bool) -> Optional[dict[str, Any]]:
    """The table behind ``key``, made if it is not there; None if something else is."""
    here: Any = start
    for part in key:
        if part not in here:
            here[part] = {}
        here = here[part]
        if lists and isinstance(here, list):
            here = here[-1]
        if not isinstance(here, dict):
            return None
    return here


class _Parser:
    def __init__(self, text: str, parse_float: Callable[[str], Any]) -> None:
        self.text = text
        self.end = len(text)
        self.pos = 0
        self.parse_float = parse_float
        self.names = _Names()
        self.data: dict[str, Any] = {}

    # -- small steps -----------------------------------------------------------
    def error(self, what: str, pos: int = -1) -> TOMLDecodeError:
        if pos < 0:
            pos = self.pos
        if pos >= self.end:
            return TOMLDecodeError(f"{what} (at end of document)")
        line = self.text.count("\n", 0, pos) + 1
        column = pos + 1 if line == 1 else pos - self.text.rindex("\n", 0, pos)
        return TOMLDecodeError(f"{what} (at line {line}, column {column})")

    def char(self) -> str:
        return self.text[self.pos] if self.pos < self.end else ""

    def skip(self, chars: str) -> None:
        while self.pos < self.end and self.text[self.pos] in chars:
            self.pos += 1

    def until(self, stop: str, wrong: frozenset[str], required: bool) -> str:
        """The text before ``stop``."""
        start = self.pos
        place = self.text.find(stop, start)
        if place < 0:
            place = self.end
            if required:
                raise self.error(f"Expected {stop!r}", place)
        for i in range(start, place):
            if self.text[i] in wrong:
                raise self.error(f"Found invalid character {self.text[i]!r}", i)
        self.pos = place
        return self.text[start:place]

    def comment(self) -> None:
        if self.char() == "#":
            self.pos += 1
            self.until("\n", _CONTROL, False)

    def comments(self) -> None:
        while True:
            before = self.pos
            self.skip(_BLANK_LINES)
            self.comment()
            if self.pos == before:
                return

    # -- lines -----------------------------------------------------------------
    def document(self) -> dict[str, Any]:
        header: _Key = ()
        while True:
            self.skip(_BLANK)
            char = self.char()
            if not char:
                break
            if char == "\n":
                self.pos += 1
                continue
            if char in _BARE or char in "\"'":
                self.assignment(header)
                self.skip(_BLANK)
            elif char == "[":
                self.names.settle()
                header = self.list_header() if self.text.startswith("[[", self.pos) else self.table_header()
                self.skip(_BLANK)
            elif char != "#":
                raise self.error("Invalid statement")
            self.comment()
            char = self.char()
            if not char:
                break
            if char != "\n":
                raise self.error("Expected newline or end of document after a statement")
            self.pos += 1
        return self.data

    def table_header(self) -> _Key:
        self.pos += 1
        self.skip(_BLANK)
        key = self.key()
        if self.names.is_explicit(key) or self.names.is_frozen(key):
            raise self.error(f"Cannot declare {key} twice")
        self.names.of(key).explicit = True
        if _table(self.data, key, True) is None:
            raise self.error("Cannot overwrite a value")
        if not self.text.startswith("]", self.pos):
            raise self.error("Expected ']' at the end of a table declaration")
        self.pos += 1
        return key

    def list_header(self) -> _Key:
        self.pos += 2
        self.skip(_BLANK)
        key = self.key()
        if self.names.is_frozen(key):
            raise self.error(f"Cannot mutate immutable namespace {key}")
        self.names.forget(key)                  # the names inside are free again
        self.names.of(key).explicit = True
        above = _table(self.data, key[:-1], True)
        if above is None:
            raise self.error("Cannot overwrite a value")
        last = key[-1]
        if last not in above:
            above[last] = [{}]
        elif isinstance(above[last], list):
            above[last].append({})
        else:
            raise self.error("Cannot overwrite a value")
        if not self.text.startswith("]]", self.pos):
            raise self.error("Expected ']]' at the end of an array declaration")
        self.pos += 2
        return key

    def assignment(self, header: _Key) -> None:
        key = self.key()
        value = self.after_key()
        above = header + key[:-1]
        for i in range(1, len(key)):
            part = header + key[:i]
            if self.names.is_explicit(part):
                raise self.error(f"Cannot redefine namespace {part}")
            self.names.pending.append(part)
        if self.names.is_frozen(above):
            raise self.error(f"Cannot mutate immutable namespace {above}")
        table = _table(self.data, above, True)
        if table is None or key[-1] in table:
            raise self.error("Cannot overwrite a value")
        if isinstance(value, (dict, list)):
            self.names.of(header + key).frozen_inside = True
        table[key[-1]] = value

    def after_key(self) -> Any:
        if self.char() != "=":
            raise self.error("Expected '=' after a key in a key/value pair")
        self.pos += 1
        self.skip(_BLANK)
        return self.value()

    def key(self) -> _Key:
        parts = [self.key_part()]
        self.skip(_BLANK)
        while self.char() == ".":
            self.pos += 1
            self.skip(_BLANK)
            parts.append(self.key_part())
            self.skip(_BLANK)
        return tuple(parts)

    def key_part(self) -> str:
        char = self.char()
        if char == "'":
            return self.literal()
        if char == '"':
            self.pos += 1
            return self.basic(False)
        start = self.pos
        while self.pos < self.end and self.text[self.pos] in _BARE:
            self.pos += 1
        if self.pos == start:
            raise self.error("Invalid initial character for a key part")
        return self.text[start:self.pos]

    # -- values ------------------------------------------------------------------
    def value(self) -> Any:
        text, pos = self.text, self.pos
        char = self.char()
        if char == '"':
            if text.startswith('"""', pos):
                return self.lines('"')
            self.pos += 1
            return self.basic(False)
        if char == "'":
            return self.lines("'") if text.startswith("'''", pos) else self.literal()
        if char == "t" and text.startswith("true", pos):
            self.pos += 4
            return True
        if char == "f" and text.startswith("false", pos):
            self.pos += 5
            return False
        if char == "[":
            return self.array()
        if char == "{":
            return self.inline_table()
        found = _DATE.match(text, pos)
        if found:
            try:
                moment = _moment(found)
            except ValueError as e:
                raise self.error("Invalid date or datetime") from e
            self.pos = found.end()
            return moment
        found = _LOCAL_TIME.match(text, pos)
        if found:
            self.pos = found.end()
            hour, minute, second, part = found.groups()
            return time(int(hour or 0), int(minute or 0), int(second or 0), _micro(part))
        found = _NUMBER.match(text, pos)
        if found:
            self.pos = found.end()
            return self.parse_float(found.group()) if found.group(1) else int(found.group(), 0)
        for length in (3, 4):
            word = text[pos:pos + length]
            if word in ("inf", "nan", "+inf", "-inf", "+nan", "-nan"):
                self.pos += length
                return self.parse_float(word)
        raise self.error("Invalid value")

    def array(self) -> list[Any]:
        self.pos += 1
        items: list[Any] = []
        self.comments()
        while self.char() != "]":
            items.append(self.value())
            self.comments()
            if self.char() == "]":
                break
            if self.char() != ",":
                raise self.error("Unclosed array")
            self.pos += 1
            self.comments()
        self.pos += 1
        return items

    def inline_table(self) -> dict[str, Any]:
        self.pos += 1
        out: dict[str, Any] = {}
        names = _Names()
        self.skip(_BLANK)
        if self.char() == "}":
            self.pos += 1
            return out
        while True:
            key = self.key()
            value = self.after_key()
            if names.is_frozen(key):
                raise self.error(f"Cannot mutate immutable namespace {key}")
            table = _table(out, key[:-1], False)
            if table is None:
                raise self.error("Cannot overwrite a value")
            if key[-1] in table:
                raise self.error(f"Duplicate inline table key {key[-1]!r}")
            table[key[-1]] = value
            self.skip(_BLANK)
            if self.char() == "}":
                self.pos += 1
                return out
            if self.char() != ",":
                raise self.error("Unclosed inline table")
            if isinstance(value, (dict, list)):
                names.of(key).frozen_inside = True
            self.pos += 1
            self.skip(_BLANK)

    # -- strings -----------------------------------------------------------------
    def literal(self) -> str:
        self.pos += 1
        found = self.until("'", _CONTROL, True)
        self.pos += 1
        return found

    def lines(self, quote: str) -> str:
        self.pos += 3
        if self.char() == "\n":
            self.pos += 1
        if quote == "'":
            found = self.until("'''", _CONTROL_IN_LINES, True)
            self.pos += 3
        else:
            found = self.basic(True)
        for _ in range(2):                      # up to two quotes may stand before the last three
            if self.char() == quote:
                self.pos += 1
                found += quote
            else:
                break
        return found

    def basic(self, lines: bool) -> str:
        wrong = _CONTROL_IN_LINES if lines else _CONTROL
        parts = []
        start = self.pos
        while self.pos < self.end:
            char = self.text[self.pos]
            if char == '"':
                if not lines:
                    parts.append(self.text[start:self.pos])
                    self.pos += 1
                    return "".join(parts)
                if self.text.startswith('"""', self.pos):
                    parts.append(self.text[start:self.pos])
                    self.pos += 3
                    return "".join(parts)
            elif char == "\\":
                parts.append(self.text[start:self.pos])
                parts.append(self.escape(lines))
                start = self.pos
                continue
            elif char in wrong:
                raise self.error(f"Illegal character {char!r}")
            self.pos += 1
        raise self.error("Unterminated string")

    def escape(self, lines: bool) -> str:
        kind = self.text[self.pos + 1:self.pos + 2]
        self.pos += 2
        if lines and kind and kind in _BLANK_LINES:   # the line goes on after the next blanks
            if kind != "\n":
                self.skip(_BLANK)
                if self.pos >= self.end:
                    return ""
                if self.char() != "\n":
                    raise self.error("Unescaped '\\' in a string")
                self.pos += 1
            self.skip(_BLANK_LINES)
            return ""
        if kind == "u" or kind == "U":
            return self.code(4 if kind == "u" else 8)
        if kind not in _ESCAPES:
            raise self.error("Unescaped '\\' in a string")
        return _ESCAPES[kind]

    def code(self, length: int) -> str:
        digits = self.text[self.pos:self.pos + length]
        if len(digits) != length or not all(c in "0123456789abcdefABCDEF" for c in digits):
            raise self.error("Invalid hex value")
        self.pos += length
        number = int(digits, 16)
        if 0xD800 <= number <= 0xDFFF or number > 0x10FFFF:
            raise self.error("Escaped character is not a Unicode scalar value")
        return chr(number)


def _micro(part: Optional[str]) -> int:
    return int(part.ljust(6, "0")) if part else 0


def _moment(found: re.Match[str]) -> Any:
    year, month, day, hour, minute, second, part, zulu, sign, off_hour, off_minute = found.groups()
    if hour is None:
        return date(int(year or 0), int(month or 0), int(day or 0))
    zone: Optional[timezone] = None
    if sign:
        offset = timedelta(hours=int(off_hour or 0), minutes=int(off_minute or 0))
        zone = timezone(offset if sign == "+" else -offset)
    elif zulu:
        zone = timezone.utc
    return datetime(int(year or 0), int(month or 0), int(day or 0), int(hour), int(minute or 0), int(second or 0),
                    _micro(part), tzinfo=zone)


def loads(s: str, /, *, parse_float: Optional[Callable[[str], Any]] = None) -> dict[str, Any]:
    def convert(text: str) -> Any:
        if parse_float is None:
            return float(text)
        value = parse_float(text)
        if isinstance(value, (dict, list)):
            raise ValueError("parse_float must not return dicts or lists")
        return value

    return _Parser(s.replace("\r\n", "\n"), convert).document()


def load(fp: Any, /, *, parse_float: Optional[Callable[[str], Any]] = None) -> dict[str, Any]:
    content = fp.read()
    if isinstance(content, str):
        raise TypeError("File must be opened in binary mode, e.g. use `open('foo.toml', 'rb')`")
    return loads(content.decode(), parse_float=parse_float)
