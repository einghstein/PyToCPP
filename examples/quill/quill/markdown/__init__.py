"""Markdown to HTML in three steps: blocks, inline text, output."""
from __future__ import annotations

from dataclasses import dataclass, field

from .blocks import BlockParser
from .html import HtmlRenderer
from .nodes import Document, Heading, walk

__all__ = ["Rendered", "TocEntry", "render", "parse"]


@dataclass
class TocEntry:
    level: int
    title: str
    anchor: str
    children: list[TocEntry] = field(default_factory=list)


@dataclass
class Rendered:
    html: str
    toc: list[TocEntry]
    words: int
    links: list[str]


def parse(text: str) -> Document:
    return BlockParser().parse(text)


def _nest(headings: list[TocEntry]) -> list[TocEntry]:
    top: list[TocEntry] = []
    stack: list[TocEntry] = []
    for entry in headings:
        while stack and stack[-1].level >= entry.level:
            stack.pop()
        (stack[-1].children if stack else top).append(entry)
        stack.append(entry)
    return top


def render(text: str, *, highlight: bool = True) -> Rendered:
    document = parse(text)
    renderer = HtmlRenderer(highlight=highlight)
    html = renderer.render(document)
    toc = _nest([TocEntry(n.level, n.plain_text().strip(), n.anchor) for n in walk(document) if isinstance(n, Heading)])
    return Rendered(html, toc, len(document.plain_text().split()), renderer.links)
