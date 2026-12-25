"""Emphasis, links, code and the like inside of a paragraph."""
from __future__ import annotations

import re
from typing import Optional

from . import nodes as n

_SPECIAL = re.compile(r"[\\`*_~\[!<&\n]|https?://|\.\.\.|--|[\"']")
_AUTOLINK = re.compile(r"<((?:https?|mailto):[^\s<>]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)>")
_BARE_URL = re.compile(r"https?://[^\s<>()]*(?:\([^\s<>()]*\)[^\s<>()]*)*")
_TAG = re.compile(r"</?[A-Za-z][\w-]*(?:\s+[\w-]+(?:=(?:\"[^\"]*\"|'[^']*'|[^\s\"'>]+))?)*\s*/?>|<!--.*?-->", re.S)
_ENTITY = re.compile(r"&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
_LINK_END = re.compile(r"\(\s*(<[^<>\n]*>|[^\s()]*(?:\([^\s()]*\)[^\s()]*)*)(?:\s+(?:\"([^\"]*)\"|'([^']*)'))?\s*\)")
_PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


class InlineParser:
    def __init__(self, references: dict[str, tuple[str, Optional[str]]], footnotes: dict[str, list[str]]) -> None:
        self.references = references
        self.footnotes = footnotes
        self.used_footnotes: list[str] = []
        self._handlers = {
            "\\": self._escape, "`": self._code, "*": self._emphasis, "_": self._emphasis, "~": self._emphasis,
            "[": self._link, "!": self._image, "<": self._angle, "&": self._entity, "\n": self._newline,
            "h": self._bare_url, ".": self._typography, "-": self._typography, '"': self._typography,
            "'": self._typography,
        }

    def parse(self, text: str) -> list[n.Node]:
        out: list[n.Node] = []
        pos = 0
        while pos < len(text):
            found = _SPECIAL.search(text, pos)
            start = found.start() if found else len(text)
            if start > pos:
                self._add_text(out, text[pos:start])
                pos = start
            if found is None:
                break
            result = self._handlers[text[pos]](text, pos)
            if result is None:
                self._add_text(out, text[pos])
                pos += 1
            else:
                node, pos = result
                if isinstance(node, n.Text):
                    self._add_text(out, node.text)
                else:
                    out.append(node)
        return out

    @staticmethod
    def _add_text(out: list[n.Node], text: str) -> None:
        if out and isinstance(out[-1], n.Text):
            out[-1].text += text
        else:
            out.append(n.Text(text))

    # -- every handler gives the node and where the text goes on, or None
    def _escape(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        following = text[pos + 1:pos + 2]
        if following == "\n":
            return n.LineBreak(), pos + 2
        if following and following in _PUNCTUATION:
            return n.Text(following), pos + 2
        return None

    def _code(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        length = 1
        while text.startswith("`", pos + length):
            length += 1
        mark = "`" * length
        end = text.find(mark, pos + length)
        while end >= 0 and (text.startswith("`", end + length)):
            while text.startswith("`", end):
                end += 1
            end = text.find(mark, end)
        if end < 0:
            return n.Text(mark), pos + length
        code = text[pos + length:end].replace("\n", " ")
        if len(code) > 2 and code[0] == code[-1] == " " and code.strip():
            code = code[1:-1]
        return n.Code(code), end + length

    def _emphasis(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        mark = text[pos]
        run = len(text[pos:]) - len(text[pos:].lstrip(mark))
        before = text[pos - 1] if pos else " "
        after = text[pos + run:pos + run + 1] or " "
        if after.isspace() or mark == "_" and before.isalnum():
            return n.Text(mark * run), pos + run
        if mark == "~":
            sizes = [2] if run == 2 else []
        else:
            sizes = [size for size in (2, 1) if size <= run]
        for size in sizes:
            end = self._closing(text, pos + size, mark, size)
            if end is not None:
                inner = self.parse(text[pos + size:end])
                kind = {("~", 2): n.Strike, (mark, 2): n.Strong}.get((mark, size), n.Emphasis)
                return kind(children=inner), end + size
        return n.Text(mark * run), pos + run

    @staticmethod
    def _closing(text: str, start: int, mark: str, size: int) -> Optional[int]:
        i = start
        depth = 0
        while i < len(text):
            c = text[i]
            if c == "\\":
                i += 2
                continue
            if c == "`":
                end = text.find("`", i + 1)
                i = end + 1 if end > 0 else i + 1
                continue
            if c == mark:
                run = len(text[i:]) - len(text[i:].lstrip(mark))
                before = text[i - 1]
                after = text[i + run:i + run + 1] or " "
                closes = not before.isspace() and not (mark == "_" and after.isalnum())
                if closes and i > start and run >= size and (run == size or run >= 3 or depth):
                    if depth and run == size:
                        depth -= 1
                    else:
                        return i + run - size
                elif not after.isspace() and run == size:
                    depth += 1
                i += run
                continue
            i += 1
        return None

    def _bracket(self, text: str, pos: int) -> Optional[int]:
        """The position of the `]` that belongs to the `[` at pos."""
        depth = 0
        i = pos
        while i < len(text):
            match text[i]:
                case "\\":
                    i += 1
                case "[":
                    depth += 1
                case "]":
                    depth -= 1
                    if depth == 0:
                        return i
            i += 1
        return None

    def _target(self, text: str, label: str, after: int) -> Optional[tuple[str, Optional[str], int]]:
        """The address behind `[label]`: `(url "title")`, `[name]` or nothing."""
        if found := _LINK_END.match(text, after):
            return found[1].strip("<>"), found[2] or found[3], found.end()
        end = after
        if text.startswith("[", after) and (close := self._bracket(text, after)) is not None:
            label = text[after + 1:close] or label
            end = close + 1
        known = self.references.get(" ".join(label.lower().split()))
        return (*known, end) if known else None

    def _link(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        close = self._bracket(text, pos)
        if close is None:
            return None
        label = text[pos + 1:close]
        if label.startswith("^") and label[1:] in self.footnotes:
            name = label[1:]
            if name not in self.used_footnotes:
                self.used_footnotes.append(name)
            return n.FootnoteRef(name, self.used_footnotes.index(name) + 1), close + 1
        target = self._target(text, label, close + 1)
        if target is None:
            return None
        url, title, end = target
        return n.Link(url, title, children=self.parse(label)), end

    def _image(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        if not text.startswith("[", pos + 1):
            return None
        close = self._bracket(text, pos + 1)
        if close is None:
            return None
        label = text[pos + 2:close]
        target = self._target(text, label, close + 1)
        if target is None:
            return None
        url, title, end = target
        alt = "".join(node.plain_text() for node in self.parse(label))
        return n.Image(url, alt, title), end

    def _angle(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        if found := _AUTOLINK.match(text, pos):
            url = found[1]
            return n.Link(url if ":" in url else f"mailto:{url}", children=[n.Text(url)]), found.end()
        if found := _TAG.match(text, pos):
            return n.RawHtml(found[0]), found.end()
        return None

    def _entity(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        if found := _ENTITY.match(text, pos):
            return n.RawHtml(found[0]), found.end()
        return None

    def _newline(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        if text[:pos].endswith("  "):
            return n.LineBreak(), pos + 1
        return None

    def _bare_url(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        found = _BARE_URL.match(text, pos)
        if found is None or pos and text[pos - 1].isalnum():
            return None
        url = found[0].rstrip(".,;:!?'\"")
        return n.Link(url, children=[n.Text(url)]), pos + len(url)

    def _typography(self, text: str, pos: int) -> Optional[tuple[n.Node, int]]:
        if text.startswith("...", pos):
            return n.Text("\u2026"), pos + 3
        if text.startswith("---", pos):
            return n.Text("\u2014"), pos + 3
        if text.startswith("--", pos):
            return n.Text("\u2013"), pos + 2
        quote = text[pos]
        if quote not in "\"'":
            return None
        opens = pos == 0 or text[pos - 1].isspace() or text[pos - 1] in "([{-\u2014\u2013"
        curly = {'"': "\u201c\u201d", "'": "\u2018\u2019"}[quote]
        return n.Text(curly[0 if opens else 1]), pos + 1
