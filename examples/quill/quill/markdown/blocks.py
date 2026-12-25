"""Splits Markdown into blocks: paragraphs, headings, lists, tables, code."""
from __future__ import annotations

import re
from collections import Counter
from typing import Callable, Iterable, Optional

from . import nodes as n
from .inline import InlineParser

_HEADING = re.compile(r"(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_RULE = re.compile(r" {0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*([\w+#-]*)[ \t]*(\{[\d,\s-]*\})?[ \t]*$")
_ITEM = re.compile(r"( {0,3})([-*+]|\d{1,9}[.)])([ \t]+|$)")
_TASK = re.compile(r"\[([ xX])\][ \t]+")
_REFERENCE = re.compile(r" {0,3}\[([^\]^][^\]]*)\]:[ \t]*(\S+)(?:[ \t]+[\"'(](.*)[\"')])?[ \t]*$")
_FOOTNOTE = re.compile(r" {0,3}\[\^([^\]]+)\]:[ \t]*(.*)$")
_TABLE_RULE = re.compile(r"[ \t]*\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_HTML = re.compile(r" {0,3}<(?:/?(?:div|section|aside|figure|table|details|summary|p|ul|ol|pre|script|style|iframe)\b|!--)",
                   re.IGNORECASE)
_SETEXT = re.compile(r" {0,3}(=+|-+)[ \t]*$")


def slugify(text: str) -> str:
    words = re.findall(r"\w+", text.lower())
    return "-".join(words) or "section"


def _ranges(spec: str) -> frozenset[int]:
    """`{1,3-5}` as the numbers in it."""
    out: set[int] = set()
    for part in spec.strip("{}").split(","):
        low, dash, high = part.strip().partition("-")
        if low.strip():
            out.update(range(int(low), int(high or low) + 1) if dash else [int(low)])
    return frozenset(out)


def split_row(line: str) -> list[str]:
    """The cells of a table row; `\\|` is a plain character, also inside of code."""
    cells = [""]
    escaped = False
    for c in line.strip().removeprefix("|"):
        if c == "|" and not escaped:
            cells.append("")
        else:
            cells[-1] = cells[-1][:-1] + "|" if c == "|" else cells[-1] + c
        escaped = c == "\\" and not escaped
    if cells[-1].strip() == "" and len(cells) > 1:
        cells.pop()
    return [c.strip() for c in cells]


class _Lines:
    """The lines still to do; every block takes some from the front."""

    def __init__(self, lines: Iterable[str]) -> None:
        self._lines = list(lines)
        self.at = 0

    def __bool__(self) -> bool:
        return self.at < len(self._lines)

    def __len__(self) -> int:
        return len(self._lines) - self.at

    @property
    def current(self) -> str:
        return self._lines[self.at]

    def peek(self, ahead: int = 1) -> Optional[str]:
        i = self.at + ahead
        return self._lines[i] if i < len(self._lines) else None

    def next(self) -> str:
        line = self._lines[self.at]
        self.at += 1
        return line

    def take_while(self, test: Callable[[str], bool]) -> list[str]:
        out = []
        while self and test(self.current):
            out.append(self.next())
        return out


class BlockParser:
    def __init__(self) -> None:
        self.references: dict[str, tuple[str, Optional[str]]] = {}
        self.footnotes: dict[str, list[str]] = {}
        self.anchors: Counter[str] = Counter()
        self.inline = InlineParser(self.references, self.footnotes)
        # The first rule that accepts a line builds the block.
        self.rules: list[Callable[[_Lines], Optional[n.Node]]] = [
            self._fence, self._indented, self._heading, self._rule, self._quote, self._list,
            self._html, self._table, self._paragraph,
        ]

    def parse(self, text: str) -> n.Document:
        lines = self._collect(text.expandtabs(4).splitlines())
        document = n.Document(children=self._blocks(lines))
        notes = self.inline.used_footnotes
        if notes:
            document.children.append(self._notes(notes))
        return document

    def _collect(self, lines: list[str]) -> list[str]:
        """Takes out link references and footnotes, which may stand anywhere."""
        out: list[str] = []
        fence = ""
        label = None
        for line in lines:
            mark = _FENCE.match(line)
            if fence:
                if mark and mark[1].startswith(fence) and not mark[2]:
                    fence = ""
            elif mark:
                fence = mark[1]
            elif found := _REFERENCE.match(line):
                key = " ".join(found[1].lower().split())
                self.references.setdefault(key, (found[2].strip("<>"), found[3]))
                continue
            elif found := _FOOTNOTE.match(line):
                label = found[1]
                self.footnotes[label] = [found[2]]
                continue
            elif label is not None and line.startswith("    "):
                self.footnotes[label].append(line[4:])
                continue
            if line.strip():
                label = None
            out.append(line)
        return out

    def _notes(self, labels: list[str]) -> n.Node:
        items: list[n.Node] = []
        done = 0
        while done < len(labels):                             # a note may refer to another one
            label = labels[done]
            done += 1
            blocks = self._blocks(self.footnotes[label])
            back = n.Link(f"#fnref-{done}", None, children=[n.Text("\u21a9")])
            if blocks and isinstance(blocks[-1], n.Paragraph):
                blocks[-1].children += [n.Text(" "), back]
            else:
                blocks.append(n.Paragraph(children=[back]))
            items.append(n.ListItem(children=blocks))
        return n.ListBlock(True, tight=False, children=items)

    def _blocks(self, lines: Iterable[str]) -> list[n.Node]:
        source = _Lines(lines)
        out: list[n.Node] = []
        while source:
            if not source.current.strip():
                source.next()
                continue
            for rule in self.rules:
                block = rule(source)
                if block is not None:
                    out.append(block)
                    break
        return out

    # -- one method for each kind of block
    def _fence(self, src: _Lines) -> Optional[n.Node]:
        found = _FENCE.match(src.current)
        if not found:
            return None
        src.next()
        mark, language, marked = found.groups()
        code = src.take_while(lambda line: not (line.strip().startswith(mark) and not line.strip().strip(mark[0])))
        if src:
            src.next()
        return n.CodeBlock("\n".join(code), language.lower(), _ranges(marked) if marked else frozenset())

    def _indented(self, src: _Lines) -> Optional[n.Node]:
        if not src.current.startswith("    "):
            return None
        code = src.take_while(lambda line: line.startswith("    ") or not line.strip())
        while code and not code[-1].strip():
            code.pop()
        return n.CodeBlock("\n".join(line[4:] for line in code))

    def _anchor(self, text: str) -> str:
        slug = slugify(text)
        self.anchors[slug] += 1
        count = self.anchors[slug]
        return slug if count == 1 else f"{slug}-{count}"

    def _make_heading(self, level: int, text: str) -> n.Heading:
        heading = n.Heading(level, children=self.inline.parse(text))
        heading.anchor = self._anchor(heading.plain_text())
        return heading

    def _heading(self, src: _Lines) -> Optional[n.Node]:
        if found := _HEADING.match(src.current):
            src.next()
            return self._make_heading(len(found[1]), found[2])
        return None

    def _rule(self, src: _Lines) -> Optional[n.Node]:
        if _RULE.match(src.current):
            src.next()
            return n.Rule()
        return None

    def _quote(self, src: _Lines) -> Optional[n.Node]:
        if not src.current.lstrip().startswith(">"):
            return None
        lines = src.take_while(lambda line: bool(line.strip()))
        stripped = [re.sub(r"^\s*> ?", "", line) for line in lines]
        return n.Quote(children=self._blocks(stripped))

    def _list(self, src: _Lines) -> Optional[n.Node]:
        first = _ITEM.match(src.current)
        if not first:
            return None
        marker = first[2]
        ordered = marker[0].isdigit()
        result = n.ListBlock(ordered, int(marker[:-1]) if ordered else 1)
        while src:
            found = _ITEM.match(src.current)
            if not found or found[2][-1] != marker[-1] or _RULE.match(src.current):
                break
            width = found.end() if found[3] else found.end() + 1
            if len(found[3]) > 4:                              # the item starts with code
                width = found.end(2) + 1
            lines = [src.next()[width:]]
            while src:
                line = src.current
                if not line.strip():
                    following = src.peek()
                    if following is None or not (following.startswith(" " * width) or _ITEM.match(following)
                                                 or not following.strip()):
                        break
                    lines.append("")
                    src.next()
                elif line.startswith(" " * width):
                    lines.append(src.next()[width:])
                elif _ITEM.match(line) or not lines[-1].strip() or self._starts_block(line):
                    break
                else:
                    lines.append(src.next().lstrip())          # goes on without indentation
            blank_end = not lines[-1].strip()
            while lines and not lines[-1].strip():
                lines.pop()
            item = n.ListItem()
            if lines and (task := _TASK.match(lines[0])):
                item.checked = task[1] != " "
                lines[0] = lines[0][task.end():]
            item.children = self._blocks(lines)
            result.children.append(item)
            more = src and _ITEM.match(src.current)
            if "" in lines and len(item.children) > 1 or blank_end and more:
                result.tight = False
        return result

    def _starts_block(self, line: str) -> bool:
        return any(p.match(line) for p in (_HEADING, _RULE, _FENCE, _ITEM, _HTML)) or line.lstrip().startswith(">")

    def _html(self, src: _Lines) -> Optional[n.Node]:
        if not _HTML.match(src.current):
            return None
        if src.current.lstrip().startswith("<!--"):
            lines = src.take_while(lambda line: "-->" not in line)
            if src:
                lines.append(src.next())
        else:
            lines = src.take_while(lambda line: bool(line.strip()))
        return n.HtmlBlock("\n".join(lines))

    def _table(self, src: _Lines) -> Optional[n.Node]:
        rule = src.peek()
        if rule is None or "|" not in src.current or not _TABLE_RULE.match(rule):
            return None
        head, marks = split_row(src.current), split_row(rule)
        if len(head) != len(marks):
            return None
        src.next()
        src.next()
        aligns = [self._align(mark) for mark in marks]
        rows = src.take_while(lambda line: "|" in line and bool(line.strip()))
        table = n.Table(header=self._row(head, aligns))
        table.children = [self._row(split_row(line), aligns) for line in rows]
        return table

    @staticmethod
    def _align(mark: str) -> n.Align:
        match mark.startswith(":"), mark.endswith(":"):
            case True, True:
                return n.Align.CENTER
            case True, False:
                return n.Align.LEFT
            case False, True:
                return n.Align.RIGHT
            case _:
                return n.Align.NONE

    def _row(self, cells: list[str], aligns: list[n.Align]) -> n.Row:
        padded = cells[:len(aligns)] + [""] * (len(aligns) - len(cells))
        return n.Row(children=[n.Cell(align, children=self.inline.parse(cell))
                               for cell, align in zip(padded, aligns)])

    def _paragraph(self, src: _Lines) -> Optional[n.Node]:
        lines = [src.next().strip()]
        while src and src.current.strip():
            if found := _SETEXT.match(src.current):
                src.next()
                return self._make_heading(1 if found[1][0] == "=" else 2, " ".join(lines))
            if self._starts_block(src.current):
                break
            line = src.next()
            lines.append(line.lstrip() if line.endswith("  ") else line.strip())
        return n.Paragraph(children=self.inline.parse("\n".join(lines)))
