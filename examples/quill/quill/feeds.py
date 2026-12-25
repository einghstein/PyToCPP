"""RSS, JSON Feed, the site map and the search index."""
from __future__ import annotations

import json
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from io import StringIO
from typing import Iterator, Sequence
from xml.sax.saxutils import escape, quoteattr

from .config import SiteConfig
from .content import Page, Site


class XmlWriter:
    """Writes indented XML; every element is a `with` block or one line."""

    def __init__(self) -> None:
        self._out = StringIO()
        self._depth = 0
        self._out.write('<?xml version="1.0" encoding="utf-8"?>\n')

    def _line(self, text: str) -> None:
        print("  " * self._depth + text, file=self._out)

    @contextmanager
    def element(self, name: str, **attributes: str) -> Iterator[None]:
        self._line(f"<{name}{self._attributes(attributes)}>")
        self._depth += 1
        yield
        self._depth -= 1
        self._line(f"</{name}>")

    def text(self, name: str, content: object, **attributes: str) -> None:
        self._line(f"<{name}{self._attributes(attributes)}>{escape(str(content))}</{name}>")

    @staticmethod
    def _attributes(values: dict[str, str]) -> str:
        return "".join(f" {k.replace('__', ':')}={quoteattr(v)}" for k, v in values.items())

    def __str__(self) -> str:
        return self._out.getvalue()


def _utc(when: datetime | None) -> datetime | None:
    return when.replace(tzinfo=timezone.utc) if when else None


def rss(config: SiteConfig, pages: Sequence[Page], built: datetime) -> str:
    xml = XmlWriter()
    with xml.element("rss", version="2.0"), xml.element("channel"):
        xml.text("title", config.title)
        xml.text("link", config.base_url)
        xml.text("description", config.description or config.title)
        xml.text("language", config.language)
        xml.text("lastBuildDate", built.strftime("%a, %d %b %Y %H:%M:%S +0000"))
        for page in pages:
            with xml.element("item"):
                xml.text("title", page.title)
                xml.text("link", config.url_for(page.url))
                xml.text("guid", config.url_for(page.url), isPermaLink="true")
                if (when := _utc(page.date)) is not None:
                    xml.text("pubDate", when.strftime("%a, %d %b %Y %H:%M:%S %z"))
                for name in [t for terms in page.terms.values() for t in terms]:
                    xml.text("category", name)
                xml.text("description", page.summary)
    return str(xml)


def json_feed(config: SiteConfig, pages: Sequence[Page]) -> str:
    items = []
    for page in pages:
        item = {
            "id": config.url_for(page.url), "url": config.url_for(page.url), "title": page.title,
            "content_html": page.html, "summary": page.summary,
        }
        if when := _utc(page.date):
            item["date_published"] = when.isoformat()
        items.append(item)
    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": config.title,
        "home_page_url": config.base_url,
        "feed_url": config.url_for("feed.json"),
        "items": items,
    }
    if config.author:
        feed["authors"] = [{"name": config.author}]
    return json.dumps(feed, indent=2, ensure_ascii=False) + "\n"


def sitemap(config: SiteConfig, urls: Sequence[tuple[str, datetime | None]]) -> str:
    xml = XmlWriter()
    with xml.element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"):
        for url, when in sorted(urls, key=lambda u: u[0]):
            with xml.element("url"):
                xml.text("loc", config.url_for(url))
                if when:
                    xml.text("lastmod", when.date().isoformat())
    return str(xml)


def search_index(site: Site) -> str:
    """For every word the numbers of the pages it is on."""
    pages = sorted(site.pages, key=lambda p: p.url)
    index: dict[str, set[int]] = {}
    for i, page in enumerate(pages):
        text = re.sub(r"<[^>]+>|&\w+;", " ", page.html) + " " + page.title
        for word in set(re.findall(r"\w{4,}", text.lower())):
            index.setdefault(word, set()).add(i)
    return json.dumps({
        "pages": [[p.url, p.title] for p in pages],
        "words": {word: sorted(numbers) for word, numbers in sorted(index.items())},
    }, ensure_ascii=False, separators=(",", ":"))
