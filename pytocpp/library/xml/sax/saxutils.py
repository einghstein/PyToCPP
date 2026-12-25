"""xml.sax.saxutils: escape(), unescape() and quoteattr(); no XMLGenerator."""
from __future__ import annotations

from typing import Mapping, Optional


def escape(data: str, entities: Optional[Mapping[str, str]] = None) -> str:
    data = data.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;")
    if entities:
        for key, value in entities.items():
            data = data.replace(key, value)
    return data


def unescape(data: str, entities: Optional[Mapping[str, str]] = None) -> str:
    data = data.replace("&lt;", "<").replace("&gt;", ">")
    if entities:
        for key, value in entities.items():
            data = data.replace(key, value)
    return data.replace("&amp;", "&")


def quoteattr(data: str, entities: Optional[Mapping[str, str]] = None) -> str:
    data = escape(data, {**(entities or {}), "\n": "&#10;", "\r": "&#13;", "\t": "&#9;"})
    if '"' not in data:
        return f'"{data}"'
    if "'" not in data:
        return f"'{data}'"
    return '"' + data.replace('"', "&quot;") + '"'
