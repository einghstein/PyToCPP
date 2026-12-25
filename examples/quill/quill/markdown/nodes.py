"""The tree of a parsed document."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterator, Optional


class Align(Enum):
    NONE = ""
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


@dataclass
class Node:
    children: list[Node] = field(default_factory=list, kw_only=True)

    def plain_text(self) -> str:
        return "".join(c.plain_text() for c in self.children)


@dataclass
class Text(Node):
    text: str

    def plain_text(self) -> str:
        return self.text


@dataclass
class Code(Node):
    text: str

    def plain_text(self) -> str:
        return self.text


class Emphasis(Node):
    pass


class Strong(Node):
    pass


class Strike(Node):
    pass


@dataclass
class LineBreak(Node):
    def plain_text(self) -> str:
        return " "


@dataclass
class Link(Node):
    url: str
    title: Optional[str] = None


@dataclass
class Image(Node):
    url: str
    alt: str
    title: Optional[str] = None

    def plain_text(self) -> str:
        return self.alt


@dataclass
class RawHtml(Node):
    html: str


# ---- blocks


class Block(Node):
    def plain_text(self) -> str:
        return super().plain_text() + "\n"


class Document(Block):
    pass


class Paragraph(Block):
    pass


class Quote(Block):
    pass


class Rule(Block):
    pass


@dataclass
class Heading(Block):
    level: int
    anchor: str = ""


@dataclass
class CodeBlock(Block):
    code: str
    language: str = ""
    marked: frozenset[int] = frozenset()

    def plain_text(self) -> str:
        return ""


@dataclass
class ListBlock(Block):
    ordered: bool
    start: int = 1
    tight: bool = True


@dataclass
class ListItem(Block):
    checked: Optional[bool] = None


@dataclass
class Cell(Node):
    align: Align = Align.NONE

    def plain_text(self) -> str:
        return super().plain_text() + " "


class Row(Block):
    pass


@dataclass
class Table(Block):
    header: Row = field(default_factory=Row)

    def plain_text(self) -> str:
        return self.header.plain_text() + super().plain_text()


@dataclass
class FootnoteRef(Node):
    label: str
    number: int = 0


@dataclass
class HtmlBlock(Block):
    html: str

    def plain_text(self) -> str:
        return ""


def walk(node: Node) -> Iterator[Node]:
    """The node and everything below it, from top to bottom."""
    yield node
    if isinstance(node, Table):
        yield from walk(node.header)
    for child in node.children:
        yield from walk(child)
