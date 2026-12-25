"""The settings at the top of a page, between two lines of +++ (TOML) or --- (simple YAML)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, NamedTuple

from .config import parse_toml
from .errors import ConfigError, ContentError


class Document(NamedTuple):
    meta: dict[str, Any]
    body: str
    first_line: int


def _scalar(text: str) -> Any:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    lowered = text.lower()
    if lowered in ("true", "yes", "on"):
        return True
    if lowered in ("false", "no", "off"):
        return False
    if lowered in ("", "null", "~"):
        return None
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(part) for part in text[1:-1].split(",") if part.strip()]
    for convert in (int, float, date.fromisoformat, datetime.fromisoformat):
        try:
            return convert(text)
        except ValueError:
            continue
    return text


def _simple_yaml(lines: list[str], path: str, first: int) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    key = None
    for number, line in enumerate(lines, first):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t", "-")):
            item = line.strip()
            if key is None or not item.startswith("-"):
                raise ContentError("this line belongs to nothing", path=path, line=number)
            if not isinstance(meta[key], list):
                if meta[key] is not None:
                    raise ContentError(f"'{key}' is both a value and a list", path=path, line=number)
                meta[key] = []
            meta[key].append(_scalar(item[1:]))
            continue
        key, colon, rest = line.partition(":")
        key = key.strip()
        if not colon:
            raise ContentError(f"expected 'name: value', found {line!r}", path=path, line=number)
        meta[key] = _scalar(rest)
    return meta


def split(text: str, path: str) -> Document:
    lines = text.splitlines()
    if not lines or lines[0].rstrip() not in ("+++", "---"):
        return Document({}, text, 1)
    fence = lines[0].rstrip()
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.rstrip() == fence)
    except StopIteration:
        raise ContentError(f"the {fence} block never ends", path=path, line=1) from None
    head, body = lines[1:end], "\n".join(lines[end + 1:])
    if fence == "---":
        return Document(_simple_yaml(head, path, 2), body, end + 2)
    try:
        return Document(parse_toml("\n".join(head), path), body, end + 2)
    except ConfigError as e:
        raise ContentError(e.message, path=path, line=(e.line or 0) + 1) from e
