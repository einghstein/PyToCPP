"""Writes a document as HTML."""
from __future__ import annotations

from html import escape
from typing import Optional

from ..highlight import highlight
from . import nodes as n


class HtmlRenderer:
    """Calls visit_<class name> for every node."""

    def __init__(self, *, highlight: bool = True) -> None:
        self.highlight = highlight
        self.links: list[str] = []
        self._tight: list[bool] = []
        self._seen_notes: set[int] = set()

    def render(self, node: n.Node) -> str:
        return self.visit(node)

    def visit(self, node: n.Node) -> str:
        method = getattr(self, f"visit_{type(node).__name__.lower()}", None)
        if method is None:
            raise NotImplementedError(f"no HTML for {type(node).__name__}")
        return method(node)

    def inside(self, node: n.Node) -> str:
        return "".join(self.visit(child) for child in node.children)

    @staticmethod
    def attributes(**values: Optional[str]) -> str:
        return "".join(f' {name.rstrip("_").replace("_", "-")}="{escape(value)}"'
                       for name, value in values.items() if value is not None)

    # -- inline
    def visit_text(self, node: n.Text) -> str:
        return escape(node.text, quote=False)

    def visit_code(self, node: n.Code) -> str:
        return f"<code>{escape(node.text, quote=False)}</code>"

    def visit_emphasis(self, node: n.Emphasis) -> str:
        return f"<em>{self.inside(node)}</em>"

    def visit_strong(self, node: n.Strong) -> str:
        return f"<strong>{self.inside(node)}</strong>"

    def visit_strike(self, node: n.Strike) -> str:
        return f"<del>{self.inside(node)}</del>"

    def visit_linebreak(self, node: n.LineBreak) -> str:
        return "<br>\n"

    def visit_link(self, node: n.Link) -> str:
        self.links.append(node.url)
        outside = node.url.startswith(("http://", "https://"))
        extra = self.attributes(href=node.url, title=node.title, rel="external" if outside else None)
        return f"<a{extra}>{self.inside(node)}</a>"

    def visit_image(self, node: n.Image) -> str:
        return f"<img{self.attributes(src=node.url, alt=node.alt, title=node.title)}>"

    def visit_rawhtml(self, node: n.RawHtml) -> str:
        return node.html

    def visit_footnoteref(self, node: n.FootnoteRef) -> str:
        anchor = "" if node.number in self._seen_notes else f' id="fnref-{node.number}"'
        self._seen_notes.add(node.number)
        return f'<sup{anchor}><a href="#fn-{node.number}">{node.number}</a></sup>'

    # -- blocks
    def visit_document(self, node: n.Document) -> str:
        *body, last = node.children or [n.Text("")]
        if isinstance(last, n.ListBlock) and self._is_notes(last):
            html = "".join(self.visit(child) for child in body)
            notes = "".join(f'<li id="fn-{i}">{self.inside(item)}</li>\n'
                            for i, item in enumerate(last.children, 1))
            return f'{html}<section class="footnotes">\n<ol>\n{notes}</ol>\n</section>\n'
        return self.inside(node)

    @staticmethod
    def _is_notes(block: n.ListBlock) -> bool:
        return any(isinstance(x, n.Link) and x.url.startswith("#fnref-") for x in n.walk(block))

    def visit_paragraph(self, node: n.Paragraph) -> str:
        if self._tight and self._tight[-1]:
            return self.inside(node)
        match node.children:
            case [n.Image(title=str() as title) as image]:
                return f"<figure>{self.visit(image)}<figcaption>{escape(title)}</figcaption></figure>\n"
            case _:
                return f"<p>{self.inside(node)}</p>\n"

    def visit_heading(self, node: n.Heading) -> str:
        return f'<h{node.level} id="{node.anchor}">{self.inside(node)}</h{node.level}>\n'

    def visit_quote(self, node: n.Quote) -> str:
        self._tight.append(False)
        html = self.inside(node)
        self._tight.pop()
        return f"<blockquote>\n{html}</blockquote>\n"

    def visit_rule(self, node: n.Rule) -> str:
        return "<hr>\n"

    def visit_codeblock(self, node: n.CodeBlock) -> str:
        code = highlight(node.code, node.language, node.marked) if self.highlight \
            else escape(node.code, quote=False)
        name = f' class="language-{escape(node.language)}"' if node.language else ""
        return f"<pre><code{name}>{code}\n</code></pre>\n"

    def visit_listblock(self, node: n.ListBlock) -> str:
        tag = "ol" if node.ordered else "ul"
        start = str(node.start) if node.ordered and node.start != 1 else None
        self._tight.append(node.tight)
        try:
            items = "".join(self.visit(item) for item in node.children)
        finally:
            self._tight.pop()
        return f"<{tag}{self.attributes(start=start)}>\n{items}</{tag}>\n"

    def visit_listitem(self, node: n.ListItem) -> str:
        box = ""
        if node.checked is not None:
            box = f'<input type="checkbox" disabled{" checked" if node.checked else ""}> '
        inner = self.inside(node)
        if self._tight[-1] and len(node.children) > 1:
            first, *rest = [self.visit(child) for child in node.children]
            inner = first + "\n" + "".join(rest)
        return f"<li>{box}{inner}</li>\n"

    def visit_table(self, node: n.Table) -> str:
        head = self._cells(node.header, "th")
        body = "".join(f"<tr>{self._cells(row, 'td')}</tr>\n" for row in node.children)
        return f"<table>\n<thead>\n<tr>{head}</tr>\n</thead>\n<tbody>\n{body}</tbody>\n</table>\n"

    def _cells(self, row: n.Node, tag: str) -> str:
        out = []
        for cell in row.children:
            assert isinstance(cell, n.Cell)
            style = f"text-align: {cell.align.value}" if cell.align is not n.Align.NONE else None
            out.append(f"<{tag}{self.attributes(style=style)}>{self.inside(cell)}</{tag}>")
        return "".join(out)

    def visit_htmlblock(self, node: n.HtmlBlock) -> str:
        return node.html + "\n"
