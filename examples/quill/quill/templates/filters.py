"""Filters, `{{ value|name(argument) }}`, and tests, `{% if value is name %}`."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date, datetime
from html import escape as html_escape
from itertools import islice
from typing import Any, Callable, Iterable
from urllib.parse import quote

from .scope import Undefined, lookup


class Markup:
    """Text that is HTML already and must not be escaped again."""

    def __init__(self, text: str) -> None:
        self.text = text

    @classmethod
    def escape(cls, value: Any) -> Markup:
        if isinstance(value, Markup):
            return value
        return cls(html_escape(to_text(value)))

    def __str__(self) -> str:
        return self.text

    def __len__(self) -> int:
        return len(self.text)

    def __add__(self, other: Any) -> Markup:
        return Markup(self.text + Markup.escape(other).text)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Markup) and self.text == other.text

    def __hash__(self) -> int:
        return hash(self.text)


def to_text(value: Any) -> str:
    match value:
        case None:
            return ""
        case bool():
            return "true" if value else "false"
        case float():
            return f"{value:g}"
        case datetime():
            return value.isoformat(sep=" ", timespec="minutes")
        case _:
            return str(value)


FILTERS: dict[str, Callable[..., Any]] = {}
TESTS: dict[str, Callable[[Any], bool]] = {}


def register(function: Callable[..., Any] | None = None, *, name: str | None = None):
    """Makes a function a filter: @register or @register(name="other")."""
    def decorate(f: Callable[..., Any]) -> Callable[..., Any]:
        FILTERS[name or f.__name__.removeprefix("do_")] = f
        return f

    return decorate(function) if function is not None else decorate


@register
def upper(value: Any) -> str:
    return to_text(value).upper()


@register
def lower(value: Any) -> str:
    return to_text(value).lower()


@register
def title(value: Any) -> str:
    return re.sub(r"\w[\w']*", lambda m: m[0][0].upper() + m[0][1:], to_text(value))


@register(name="length")
def count(value: Any) -> int:
    return len(value)


@register
def safe(value: Any) -> Markup:
    return value if isinstance(value, Markup) else Markup(to_text(value))


@register
def escape(value: Any) -> Markup:
    return Markup.escape(value)


@register
def default(value: Any, other: Any = "", also_false: bool = False) -> Any:
    if isinstance(value, Undefined) or value is None or also_false and not value:
        return other
    return value


@register
def join(values: Iterable[Any], separator: str = "") -> Any:
    items = list(values)
    if any(isinstance(item, Markup) for item in items):
        return Markup(Markup.escape(separator).text.join(Markup.escape(item).text for item in items))
    return separator.join(to_text(item) for item in items)


@register
def replace(value: Any, old: str, new: str) -> str:
    return to_text(value).replace(old, new)


@register
def truncate(value: Any, length: int = 80, end: str = "\u2026") -> str:
    text = to_text(value)
    if len(text) <= length:
        return text
    return text[:length].rsplit(" ", 1)[0].rstrip(" ,.;:") + end


@register
def striptags(value: Any) -> str:
    return " ".join(re.sub(r"<[^>]+>", "", to_text(value)).split())


@register(name="date")
def do_date(value: Any, pattern: str = "%d %B %Y") -> str:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, (date, datetime)):
        raise ValueError(f"not a date: {value!r}")
    return value.strftime(pattern).lstrip("0")


@register(name="round")
def do_round(value: float, digits: int = 0) -> Any:
    return round(value, digits) if digits else round(value)


@register
def filesize(value: int) -> str:
    size = float(value)
    for unit in ("B", "kB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"


@register(name="sort")
def do_sort(values: Iterable[Any], attribute: str | None = None, reverse: bool = False) -> list[Any]:
    def key(item: Any) -> Any:
        found = item if attribute is None else lookup(item, attribute)
        return found.lower() if isinstance(found, str) else found

    return sorted(values, key=key, reverse=reverse)


@register(name="map")
def do_map(values: Iterable[Any], attribute: str) -> list[Any]:
    return [lookup(v, attribute) for v in values]


@register
def where(values: Iterable[Any], attribute: str, wanted: Any = True) -> list[Any]:
    return [v for v in values if lookup(v, attribute) == wanted]


@register
def groupby(values: Iterable[Any], attribute: str) -> list[tuple[Any, list[Any]]]:
    groups: defaultdict[Any, list[Any]] = defaultdict(list)
    for value in values:
        groups[lookup(value, attribute)].append(value)
    return sorted(groups.items(), key=lambda pair: str(pair[0]))


@register
def first(values: Iterable[Any]) -> Any:
    return next(iter(values), Undefined("first"))


@register
def last(values: Iterable[Any]) -> Any:
    items = list(values)
    return items[-1] if items else Undefined("last")


@register
def limit(values: Iterable[Any], n: int) -> list[Any]:
    return list(islice(values, n))


@register
def batch(values: Iterable[Any], size: int) -> list[list[Any]]:
    it = iter(values)
    return list(iter(lambda: list(islice(it, size)), []))


@register(name="sum")
def do_sum(values: Iterable[Any], attribute: str | None = None) -> Any:
    return sum(v if attribute is None else lookup(v, attribute) for v in values)


@register
def tojson(value: Any) -> Markup:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return Markup(text.replace("<", "\\u003c"))


@register
def urlencode(value: Any) -> str:
    return quote(to_text(value))


TESTS.update({
    "defined": lambda v: not isinstance(v, Undefined),
    "undefined": lambda v: isinstance(v, Undefined),
    "none": lambda v: v is None,
    "string": lambda v: isinstance(v, (str, Markup)),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "even": lambda v: v % 2 == 0,
    "odd": lambda v: v % 2 == 1,
    "mapping": lambda v: isinstance(v, dict),
    "iterable": lambda v: hasattr(v, "__iter__"),
})
