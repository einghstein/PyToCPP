"""Pages, sections and the whole site."""
from __future__ import annotations

import csv
import json
import logging
from bisect import insort
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import cached_property, total_ordering
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Iterator, Sequence

from . import frontmatter, markdown
from .config import SiteConfig, parse_toml
from .errors import ContentError
from .markdown.blocks import slugify

log = logging.getLogger(__name__)

_KNOWN = {"title", "date", "draft", "weight", "slug", "template", "summary", "aliases"}


@total_ordering
@dataclass(eq=False)
class Page:
    source: str
    title: str
    url: str
    body: str
    template: str = "page.html"
    date: datetime | None = None
    draft: bool = False
    weight: int = 0
    summary: str = ""
    aliases: list[str] = field(default_factory=list)
    terms: dict[str, list[str]] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    section: Section | None = field(default=None, repr=False)
    prev: Page | None = field(default=None, repr=False)
    next: Page | None = field(default=None, repr=False)
    html: str = ""
    toc: list[markdown.TocEntry] = field(default_factory=list)
    words: int = 0
    links: list[str] = field(default_factory=list)

    @property
    def sort_key(self) -> tuple[int, float, str]:
        when = -self.date.timestamp() if self.date else 0.0
        return self.weight or 1_000_000, when, self.title.lower()

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Page) and self.url == other.url

    def __lt__(self, other: Page) -> bool:
        return self.sort_key < other.sort_key

    def __hash__(self) -> int:
        return hash(self.url)

    @property
    def reading_time(self) -> int:
        return max(1, round(self.words / 200))

    @property
    def output(self) -> PurePosixPath:
        path = PurePosixPath(self.url.lstrip("/"))
        return path if path.suffix else path / "index.html"

    @classmethod
    def read(cls, path: Path, root: Path, config: SiteConfig) -> Page:
        name = path.relative_to(root).as_posix()
        doc = frontmatter.split(path.read_text(encoding="utf-8"), name)
        meta = dict(doc.meta)
        title = meta.get("title") or path.stem.replace("-", " ").capitalize()
        when = cls._date(meta.get("date"), name) or cls._date_in_name(path.stem)
        stem = path.stem[11:] if cls._date_in_name(path.stem) else path.stem
        slug = str(meta.get("slug", slugify(stem)))
        folder = path.parent.relative_to(root).as_posix()
        parts = [p for p in (*folder.split("/"), slug if slug != "index" else "") if p not in ("", ".")]
        page = cls(
            source=name, title=str(title), url="/" + "".join(f"{p}/" for p in parts), body=doc.body,
            template=meta.get("template", "page.html"), date=when, draft=bool(meta.get("draft", False)),
            weight=int(meta.get("weight", 0)), summary=meta.get("summary", ""), aliases=meta.get("aliases", []),
        )
        for taxonomy in config.taxonomies:
            terms = meta.pop(taxonomy, None) or []
            page.terms[taxonomy] = [str(t) for t in (terms if isinstance(terms, list) else [terms])]
        page.params = {k: v for k, v in meta.items() if k not in _KNOWN}
        return page

    @staticmethod
    def _date(value: Any, name: str) -> datetime | None:
        match value:
            case None:
                return None
            case datetime():
                return value
            case date():
                return datetime(value.year, value.month, value.day)
            case str():
                try:
                    return datetime.fromisoformat(value)
                except ValueError as e:
                    raise ContentError(str(e), path=name) from e
        raise ContentError(f"the date is a {type(value).__name__}", path=name)

    @staticmethod
    def _date_in_name(stem: str) -> datetime | None:
        try:
            return datetime.strptime(stem[:10], "%Y-%m-%d") if stem[10:11] == "-" else None
        except ValueError:
            return None

    def convert(self, config: SiteConfig) -> None:
        """Markdown to HTML; a line with <!--more--> ends the summary."""
        intro, more, _ = self.body.partition("<!--more-->")
        result = markdown.render(self.body.replace("<!--more-->", ""))
        self.html, self.toc, self.words, self.links = result.html, result.toc, result.words, result.links
        if not self.summary:
            text = markdown.parse(intro if more else self.body).plain_text().split()
            limit = len(text) if more else config.summary_words
            self.summary = " ".join(text[:limit]) + ("\u2026" if len(text) > limit else "")


@dataclass(eq=False)
class Section:
    name: str
    title: str
    url: str
    pages: list[Page] = field(default_factory=list)
    index: Page | None = None

    def __len__(self) -> int:
        return len(self.pages)

    def __iter__(self) -> Iterator[Page]:
        return iter(self.pages)

    def add(self, page: Page) -> None:
        page.section = self
        insort(self.pages, page)

    def link_neighbours(self) -> None:
        for before, after in zip(self.pages, self.pages[1:]):
            before.next, after.prev = after, before


@dataclass(frozen=True)
class Term:
    taxonomy: str
    name: str

    @property
    def slug(self) -> str:
        return slugify(self.name)

    @property
    def url(self) -> str:
        return f"/{self.taxonomy}/{self.slug}/"


class Paginator(Sequence["PageOf"]):
    """Cuts a list of pages into numbered parts."""

    def __init__(self, pages: Sequence[Page], size: int, url: str) -> None:
        self.pages = pages
        self.size = size
        self.url = url

    def __len__(self) -> int:
        return max(1, -(-len(self.pages) // self.size))

    def __getitem__(self, i):
        if not 0 <= i < len(self):
            raise IndexError(i)
        return PageOf(self, i + 1)

    def address(self, number: int) -> str:
        return self.url if number == 1 else f"{self.url}page/{number}/"


@dataclass
class PageOf:
    paginator: Paginator
    number: int

    @cached_property
    def pages(self) -> Sequence[Page]:
        size = self.paginator.size
        return self.paginator.pages[(self.number - 1) * size:self.number * size]

    @property
    def total(self) -> int:
        return len(self.paginator)

    @property
    def url(self) -> str:
        return self.paginator.address(self.number)

    @property
    def newer(self) -> str | None:
        return self.paginator.address(self.number - 1) if self.number > 1 else None

    @property
    def older(self) -> str | None:
        return self.paginator.address(self.number + 1) if self.number < self.total else None


class Site:
    def __init__(self, config: SiteConfig, root: Path) -> None:
        self.config = config
        self.root = root
        self.pages: list[Page] = []
        self.sections: dict[str, Section] = {}
        self.data: dict[str, Any] = {}

    def __getitem__(self, url: str) -> Page:
        for page in self.pages:
            if page.url == url:
                return page
        raise KeyError(url)

    def load(self, drafts: bool = False) -> None:
        content = self.root / "content"
        if not content.is_dir():
            raise ContentError("there is no folder 'content'", path=str(self.root))
        for path in sorted(content.rglob("*.md")):
            page = Page.read(path, content, self.config)
            if page.draft and not (drafts or self.config.drafts):
                log.info("skipping the draft %s", page.source)
                continue
            self.add(page)
        for section in self.sections.values():
            section.link_neighbours()
        self.data = dict(self._read_data())
        self._check()

    def add(self, page: Page) -> None:
        self.pages.append(page)
        folder, _, name = page.source.rpartition("/")
        if not folder:
            return
        section = self.sections.get(folder)
        if section is None:
            section = self.sections[folder] = Section(folder, folder.split("/")[-1].capitalize(), f"/{folder}/")
        if name == "index.md":
            section.index = page
            section.title = page.title
        else:
            section.add(page)

    def _read_data(self) -> Iterator[tuple[str, Any]]:
        """Tables and settings in data/, by file name."""
        folder = self.root / "data"
        for path in sorted(folder.iterdir()) if folder.is_dir() else []:
            match path.suffix:
                case ".json":
                    try:
                        yield path.stem, json.loads(path.read_text(encoding="utf-8"))
                    except json.JSONDecodeError as e:
                        raise ContentError(e.msg, path=f"data/{path.name}", line=e.lineno) from e
                case ".toml":
                    yield path.stem, parse_toml(path.read_text(encoding="utf-8"), path.name)
                case ".csv":
                    with path.open(newline="", encoding="utf-8") as f:
                        yield path.stem, list(csv.DictReader(f))
                case other:
                    log.warning("no idea how to read data/%s (%s)", path.name, other or "no ending")

    def _check(self) -> None:
        seen: dict[str, Page] = {}
        for page in self.pages:
            if (other := seen.setdefault(page.url, page)) is not page:
                raise ContentError(f"has the same address as {other.source}: {page.url}", path=page.source)

    def terms(self, taxonomy: str) -> dict[Term, list[Page]]:
        found: defaultdict[Term, list[Page]] = defaultdict(list)
        for page in sorted(self.pages):
            for name in page.terms.get(taxonomy, ()):
                found[Term(taxonomy, name)].append(page)
        return dict(sorted(found.items(), key=lambda pair: (-len(pair[1]), pair[0].name.lower())))

    @property
    def regular(self) -> list[Page]:
        """The pages that belong to a list, the latest first."""
        return sorted(p for s in self.sections.values() for p in s)

    def broken_links(self, extra: Iterable[str] = ()) -> Iterator[tuple[Page, str]]:
        known = {p.url for p in self.pages} | {a for p in self.pages for a in p.aliases} | set(extra)
        for page in self.pages:
            for link in page.links:
                target = link.partition("#")[0]
                if target.startswith("/") and target not in known:
                    yield page, link
