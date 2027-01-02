"""pprint: values over several lines, at most `width` wide."""
from __future__ import annotations

import dataclasses
import sys
from collections import Counter, OrderedDict, defaultdict, deque
from functools import cmp_to_key
from types import SimpleNamespace
from typing import Any, Optional

from _containers import shown_as


def _before(x: Any, y: Any) -> int:
    """-1 if x comes first; what cannot be compared goes by the name of its type."""
    try:
        return -1 if x < y else 0
    except TypeError:
        return -1 if (type(x).__name__, repr(x)) < (type(y).__name__, repr(y)) else 0


def _sorted(items: Any) -> list[Any]:
    return sorted(items, key=cmp_to_key(_before))


class PrettyPrinter:
    def __init__(self, indent: int = 1, width: int = 80, depth: Optional[int] = None, stream: Any = None, *,
                 compact: bool = False, sort_dicts: bool = True, underscore_numbers: bool = False) -> None:
        if indent < 0:
            raise ValueError("indent must be >= 0")
        if depth is not None and depth <= 0:
            raise ValueError("depth must be > 0")
        if not width:
            raise ValueError("width must be != 0")
        self._indent = indent
        self._width = width
        self._depth = 0 if depth is None else depth
        self._stream = stream
        self._compact = compact
        self._sort = sort_dicts
        self._underscores = underscore_numbers
        self._open: list[Any] = []

    def pprint(self, object: Any) -> None:
        text = self.pformat(object) + "\n"
        if self._stream is None:
            sys.stdout.write(text)
        else:
            self._stream.write(text)

    def pformat(self, object: Any) -> str:
        out: list[str] = []
        self._format(object, out, 0, 0, 1)
        return "".join(out)

    # -- on one line ---------------------------------------------------------
    def _short(self, x: Any, level: int) -> str:
        """repr(x), with sorted dicts and "..." below the depth."""
        if isinstance(x, bool):
            return repr(x)
        if isinstance(x, int) and type(x).__name__ == "int":
            return f"{x:_d}" if self._underscores else repr(x)
        name = shown_as(x)
        if name not in ("dict", "list", "tuple"):
            return repr(x)
        if len(x) == 0:
            return repr(x)
        left, right = {"dict": "{}", "list": "[]", "tuple": "()"}[name]
        if name == "tuple" and len(x) == 1:
            right = ",)"
        if self._depth and level >= self._depth:
            return f"{left}...{right}"
        if self._is_open(x):
            return f"<Recursion on {name} with id={id(x)}>"
        self._open.append(x)
        parts: list[str] = []
        if name == "dict":
            for key in self._keys(x):
                parts.append(f"{self._short(key, level + 1)}: {self._short(x[key], level + 1)}")
        else:
            parts = [self._short(item, level + 1) for item in x]
        self._open.pop()
        return left + ", ".join(parts) + right

    def _is_open(self, x: Any) -> bool:
        return any(x is other for other in self._open)

    def _keys(self, x: Any) -> list[Any]:
        return _sorted(list(x)) if self._sort else list(x)

    # -- over several lines --------------------------------------------------
    def _format(self, x: Any, out: list[str], indent: int, after: int, level: int) -> None:
        """`indent`: the column where x starts; `after`: how much still follows on its last line."""
        if self._is_open(x):
            out.append(f"<Recursion on {type(x).__name__} with id={id(x)}>")
            return
        short = self._short(x, level - 1)
        if len(short) > self._width - indent - after:
            self._open.append(x)
            done = self._long(x, out, indent, after, level, short)
            self._open.pop()
            if done:
                return
        out.append(short)

    def _long(self, x: Any, out: list[str], indent: int, after: int, level: int, short: str) -> bool:
        name = shown_as(x)
        if name == "dict":
            self._dict(x, self._keys(x), out, indent, after, level)
        elif name == "OrderedDict":
            if not len(x):
                return False
            out.append("OrderedDict(")
            self._format(list(x.items()), out, indent + 12, after + 1, level + 1)
            out.append(")")
        elif name == "list":
            self._items(x, out, "[", "]", indent, after, level)
        elif name == "tuple":
            self._items(list(x), out, "(", ",)" if len(x) == 1 else ")", indent, after, level)
        elif name in ("set", "frozenset"):
            if not len(x):
                return False
            extra = 0 if name == "set" else 10
            self._items(_sorted(list(x)), out, "{" if name == "set" else "frozenset({", "}" if name == "set" else "})",
                        indent + extra, after, level)
        elif name == "str":
            return self._text(x, out, indent, after, level)
        elif name == "bytes":
            return self._bytes(x, out, indent, after, level)
        elif name == "deque":
            if not len(x):
                return False
            out.append("deque(")
            self._items(list(x), out, "[", "]", indent + 6, after + 1 if x.maxlen is None else 1, level)
            out.append(")" if x.maxlen is None else f",\n{' ' * (indent + 6)}maxlen={x.maxlen})")
        elif name == "defaultdict":
            if not len(x):
                return False
            out.append(f"defaultdict({x.default_factory!r},\n{' ' * (indent + 12)}")
            self._dict(x, self._keys(x), out, indent + 12, after + 1, level)
            out.append(")")
        elif name == "Counter":
            if not len(x):
                return False
            out.append("Counter({")
            if self._indent > 1:
                out.append(" " * (self._indent - 1))
            self._pairs(x, [key for key, _ in x.most_common()], out, indent + 8, after + 2, level)
            out.append("})")
        elif name == "SimpleNamespace":
            out.append("namespace(")
            self._fields(dict(vars(x)), out, indent + 10, after, level)
            out.append(")")
        elif dataclasses.is_dataclass(x):
            out.append(name + "(")
            shown = {f.name: getattr(x, f.name) for f in dataclasses.fields(x) if f.repr}
            self._fields(shown, out, indent + len(name) + 1, after, level)
            out.append(")")
        else:
            return False
        return True

    def _dict(self, x: Any, keys: list[Any], out: list[str], indent: int, after: int, level: int) -> None:
        out.append("{")
        if self._indent > 1:
            out.append(" " * (self._indent - 1))
        if keys:
            self._pairs(x, keys, out, indent, after + 1, level)
        out.append("}")

    def _pairs(self, x: Any, keys: list[Any], out: list[str], indent: int, after: int, level: int) -> None:
        indent += self._indent
        for i, key in enumerate(keys):
            last = i == len(keys) - 1
            shown = self._short(key, level)
            out.append(f"{shown}: ")
            self._format(x[key], out, indent + len(shown) + 2, after if last else 1, level + 1)
            if not last:
                out.append(",\n" + " " * indent)

    def _fields(self, fields: dict[str, Any], out: list[str], indent: int, after: int, level: int) -> None:
        for i, (name, value) in enumerate(fields.items()):
            last = i == len(fields) - 1
            out.append(f"{name}=")
            if self._is_open(value):
                out.append("...")
            else:
                self._format(value, out, indent + len(name) + 1, after if last else 1, level + 1)
            if not last:
                out.append(",\n" + " " * indent)

    def _items(self, items: list[Any], out: list[str], left: str, right: str, indent: int, after: int,
               level: int) -> None:
        out.append(left)
        indent += self._indent
        if self._indent > 1:
            out.append(" " * (self._indent - 1))
        after += len(right)
        line = "\n" + " " * indent
        width = room = self._width - indent + 1
        separator = ""
        for i, item in enumerate(items):
            last = i == len(items) - 1
            if last:
                room -= after
                width -= after
            if self._compact:
                shown = self._short(item, level)
                need = len(shown) + 2
                if room < need:
                    room = width
                    if separator:
                        separator = "," + line
                if room >= need:
                    room -= need
                    out.append(separator + shown)
                    separator = ", "
                    continue
            out.append(separator)
            separator = "," + line
            self._format(item, out, indent, after if last else 1, level + 1)
        out.append(right)

    def _text(self, x: str, out: list[str], indent: int, after: int, level: int) -> bool:
        """A long string in pieces that end at blanks."""
        if not x:
            return False
        if level == 1:
            indent += 1
            after += 1
        width = room = self._width - indent
        pieces: list[str] = []
        lines = x.splitlines(True)
        for i, line in enumerate(lines):
            if i == len(lines) - 1:
                room -= after
            if len(repr(line)) <= room:
                pieces.append(repr(line))
                continue
            words = _words(line)
            now = ""
            for j, word in enumerate(words):
                if j == len(words) - 1 and i == len(lines) - 1:
                    width -= after
                if now and len(repr(now + word)) > width:
                    pieces.append(repr(now))
                    now = ""
                now += word
            if now:
                pieces.append(repr(now))
        if len(pieces) == 1:
            out.append(pieces[0])
            return True
        text = ("\n" + " " * indent).join(pieces)
        out.append(f"({text})" if level == 1 else text)
        return True

    def _bytes(self, x: bytes, out: list[str], indent: int, after: int, level: int) -> bool:
        if len(x) <= 4:
            return False
        if level == 1:
            indent += 1
            after += 1
        width = self._width - indent
        pieces: list[str] = []
        now = b""
        last = len(x) // 4 * 4
        for i in range(0, len(x), 4):
            part = x[i:i + 4]
            if i == last:
                width -= after
            if now and len(repr(now + part)) > width:
                pieces.append(repr(now))
                now = part
            else:
                now += part
        if now:
            pieces.append(repr(now))
        text = ("\n" + " " * indent).join(pieces)
        out.append(f"({text})" if level == 1 else text)
        return True


def _words(line: str) -> list[str]:
    """Each word together with the blanks after it."""
    words: list[str] = []
    start = 0
    for i in range(1, len(line)):
        if line[i - 1].isspace() and not line[i].isspace():
            words.append(line[start:i])
            start = i
    words.append(line[start:])
    return words


def pformat(object: Any, indent: int = 1, width: int = 80, depth: Optional[int] = None, *, compact: bool = False,
            sort_dicts: bool = True, underscore_numbers: bool = False) -> str:
    return PrettyPrinter(indent, width, depth, compact=compact, sort_dicts=sort_dicts,
                         underscore_numbers=underscore_numbers).pformat(object)


def pprint(object: Any, stream: Any = None, indent: int = 1, width: int = 80, depth: Optional[int] = None, *,
           compact: bool = False, sort_dicts: bool = True, underscore_numbers: bool = False) -> None:
    PrettyPrinter(indent, width, depth, stream, compact=compact, sort_dicts=sort_dicts,
                  underscore_numbers=underscore_numbers).pprint(object)


def pp(object: Any, stream: Any = None, indent: int = 1, width: int = 80, depth: Optional[int] = None, *,
       compact: bool = False, sort_dicts: bool = False, underscore_numbers: bool = False) -> None:
    PrettyPrinter(indent, width, depth, stream, compact=compact, sort_dicts=sort_dicts,
                  underscore_numbers=underscore_numbers).pprint(object)


def saferepr(object: Any) -> str:
    return PrettyPrinter()._short(object, 0)
