"""Reads quill.toml: a useful part of TOML, and the settings of a site."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from .errors import ConfigError

_KEY = re.compile(r"[A-Za-z0-9_-]+")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?")
_NUMBER = re.compile(r"[+-]?\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


class _Scanner:
    """Walks over the text of one value, which may span several lines."""

    def __init__(self, text: str, path: str) -> None:
        self.text = text
        self.pos = 0
        self.path = path

    @property
    def line(self) -> int:
        return self.text.count("\n", 0, self.pos) + 1

    def fail(self, message: str) -> ConfigError:
        return ConfigError(message, path=self.path, line=self.line)

    def peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def take(self, expected: str) -> None:
        if not self.text.startswith(expected, self.pos):
            raise self.fail(f"expected {expected!r}, found {self.peek() or 'the end of the file'!r}")
        self.pos += len(expected)

    def match(self, pattern: re.Pattern[str]) -> str | None:
        found = pattern.match(self.text, self.pos)
        if found is None:
            return None
        self.pos = found.end()
        return found.group()

    def skip(self, newlines: bool = True) -> None:
        while (c := self.peek()) and (c in " \t" or newlines and c in "\r\n" or c == "#"):
            if c == "#":
                end = self.text.find("\n", self.pos)
                self.pos = len(self.text) if end < 0 else end
            else:
                self.pos += 1


def _string(s: _Scanner) -> str:
    quote = s.peek()
    s.pos += 1
    out = []
    while (c := s.peek()) != quote:
        if c in ("", "\n"):
            raise s.fail("unterminated string")
        s.pos += 1
        if c == "\\" and quote == '"':
            code = s.peek()
            s.pos += 1
            if code == "u":
                digits = s.text[s.pos:s.pos + 4]
                try:
                    c = chr(int(digits, 16))
                except ValueError:
                    raise s.fail(f"bad escape \\u{digits}") from None
                s.pos += 4
            elif code in _ESCAPES:
                c = _ESCAPES[code]
            else:
                raise s.fail(f"unknown escape \\{code}")
        out.append(c)
    s.pos += 1
    return "".join(out)


def _value(s: _Scanner) -> Any:
    c = s.peek()
    if c in ('"', "'"):
        return _string(s)
    if c == "[":
        s.pos += 1
        items = []
        s.skip()
        while s.peek() != "]":
            items.append(_value(s))
            s.skip()
            if s.peek() == ",":
                s.pos += 1
                s.skip()
            elif s.peek() != "]":
                raise s.fail("expected ',' or ']' in a list")
        s.pos += 1
        return items
    if c == "{":
        s.pos += 1
        table: dict[str, Any] = {}
        s.skip(newlines=False)
        while s.peek() != "}":
            name = _key(s)
            s.skip(newlines=False)
            s.take("=")
            s.skip(newlines=False)
            table[name] = _value(s)
            s.skip(newlines=False)
            if s.peek() == ",":
                s.pos += 1
                s.skip(newlines=False)
        s.pos += 1
        return table
    if (text := s.match(_DATE)) is not None:
        return datetime.fromisoformat(text) if len(text) > 10 else date.fromisoformat(text)
    if (text := s.match(_NUMBER)) is not None:
        text = text.replace("_", "")
        return int(text) if re.fullmatch(r"[+-]?\d+", text) else float(text)
    word = s.match(_KEY)
    if word in ("true", "false"):
        return word == "true"
    raise s.fail(f"cannot read the value {word or c!r}")


def _key(s: _Scanner) -> str:
    if s.peek() in ('"', "'"):
        return _string(s)
    name = s.match(_KEY)
    if name is None:
        raise s.fail(f"expected a name, found {s.peek()!r}")
    return name


def _dotted(s: _Scanner) -> list[str]:
    parts = [_key(s)]
    s.skip(newlines=False)
    while s.peek() == ".":
        s.pos += 1
        s.skip(newlines=False)
        parts.append(_key(s))
        s.skip(newlines=False)
    return parts


def _descend(table: dict[str, Any], parts: list[str], s: _Scanner) -> dict[str, Any]:
    for part in parts:
        inner = table.setdefault(part, {})
        if isinstance(inner, list) and inner:
            inner = inner[-1]
        if not isinstance(inner, dict):
            raise s.fail(f"'{part}' is not a table")
        table = inner
    return table


def parse_toml(text: str, path: str = "<toml>") -> dict[str, Any]:
    root: dict[str, Any] = {}
    current = root
    s = _Scanner(text, path)
    s.skip()
    while s.peek():
        if s.text.startswith("[[", s.pos):
            s.take("[[")
            *parents, last = _dotted(s)
            s.take("]]")
            entries = _descend(root, parents, s).setdefault(last, [])
            current = {}
            entries.append(current)
        elif s.peek() == "[":
            s.take("[")
            names = _dotted(s)
            s.take("]")
            current = _descend(root, names, s)
        else:
            *parents, last = _dotted(s)
            s.take("=")
            s.skip(newlines=False)
            table = _descend(current, parents, s)
            if last in table:
                raise s.fail(f"'{last}' is set twice")
            table[last] = _value(s)
        s.skip(newlines=False)
        if s.peek() not in ("", "\n", "\r"):
            raise s.fail(f"unexpected {s.peek()!r} at the end of the line")
        s.skip()
    return root


@dataclass
class MenuItem:
    title: str
    url: str
    weight: int = 0


@dataclass
class SiteConfig:
    title: str = "Untitled"
    base_url: str = "/"
    language: str = "en"
    author: str = ""
    description: str = ""
    paginate: int = 5
    drafts: bool = False
    summary_words: int = 30
    taxonomies: list[str] = field(default_factory=lambda: ["tags"])
    menu: list[MenuItem] = field(default_factory=list)
    plugins: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> SiteConfig:
        try:
            raw = parse_toml(path.read_text(encoding="utf-8"), path.name)
        except FileNotFoundError:
            raise ConfigError("no quill.toml here", path=str(path.parent)) from None
        return cls.from_dict(raw, path.name)

    @classmethod
    def from_dict(cls, raw: dict[str, Any], path: str) -> SiteConfig:
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(raw) - known)
        if unknown:
            raise ConfigError(f"unknown setting{'s' if len(unknown) > 1 else ''}: {', '.join(unknown)}",
                              path=path)
        config = cls(
            title=str(raw.get("title", "Untitled")),
            base_url=str(raw.get("base_url", "/")),
            language=str(raw.get("language", "en")),
            author=str(raw.get("author", "")),
            description=str(raw.get("description", "")),
            paginate=int(raw.get("paginate", 5)),
            drafts=bool(raw.get("drafts", False)),
            summary_words=int(raw.get("summary_words", 30)),
            taxonomies=[str(t) for t in raw.get("taxonomies", ["tags"])],
            plugins=[str(p) for p in raw.get("plugins", [])],
            params=dict(raw.get("params", {})),
        )
        for i, item in enumerate(raw.get("menu", []), 1):
            try:
                config.menu.append(MenuItem(**item))
            except TypeError as e:
                raise ConfigError(f"menu item {i}: {e}", path=path) from e
        config.menu.sort(key=lambda m: (m.weight, m.title))
        if config.paginate < 1:
            raise ConfigError(f"paginate must be at least 1, not {config.paginate}", path=path)
        if not config.base_url.endswith("/"):
            config.base_url += "/"
        return config

    def url_for(self, path: str) -> str:
        return self.base_url + path.lstrip("/")

    def describe(self) -> Iterator[str]:
        for f in fields(self):
            value = getattr(self, f.name)
            if value not in ("", [], {}):
                yield f"{f.name} = {value!r}"
