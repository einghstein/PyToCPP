"""One build: reads the site, renders every page, writes what changed."""
from __future__ import annotations

import logging
import shutil
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterator

from . import __version__, feeds, plugins
from .cache import BuildCache
from .config import SiteConfig
from .content import Page, Paginator, Site
from .errors import QuillError, TemplateError
from .templates import Environment, Markup

log = logging.getLogger(__name__)

Job = tuple[str, Callable[[], str]]


def _plural(word: str, n: int) -> str:
    return "" if n == 1 else "es" if word.endswith("s") else "s"


@dataclass
class Report:
    written: int = 0
    unchanged: int = 0
    removed: int = 0
    size: int = 0
    seconds: float = 0.0
    kinds: Counter[str] = field(default_factory=Counter)
    broken: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        kinds = ", ".join(f"{n} {kind}{_plural(kind, n)}" for kind, n in sorted(self.kinds.items()))
        return f"{self.written} written, {self.unchanged} unchanged, {self.removed} removed ({kinds})"


class Builder:
    def __init__(self, root: Path, output: Path, *, jobs: int = 4, drafts: bool = False, incremental: bool = True,
                 now: datetime | None = None) -> None:
        self.root = root
        self.output = output
        self.jobs = jobs
        self.drafts = drafts
        self.now = now or datetime.now()
        self.config = SiteConfig.load(root / "quill.toml")
        self.site = Site(self.config, root)
        self.plugins = plugins.create(self.config.plugins, self.config.params)
        self.cache = BuildCache(output / ".quill-cache.json", incremental)
        self.report = Report()
        self.env = Environment(root / "templates", site=self.site, config=self.config, now=self.now,
                               version=__version__, url=self._url)
        for p in self.plugins:
            p.templates(self.env)

    def _url(self, target: Any) -> str:
        if isinstance(target, Page):
            return self.config.url_for(target.url)
        return self.config.url_for(str(target))

    # -- steps
    def build(self) -> Report:
        started = time.perf_counter()
        self.site.load(self.drafts)
        with self.cache:
            for page in self.site.pages:
                self._convert(page)
            jobs = list(self._jobs())
            with ThreadPoolExecutor(max_workers=self.jobs) as pool:
                # map() keeps the order, whichever thread is first
                for name, text in pool.map(self._run, jobs):
                    self._write(name, text.encode("utf-8"))
            self._extras([name for name, _ in jobs])
            self._static()
            self._remove_stale()
        self.report.broken = [f"{page.source}: {link}" for page, link in self.site.broken_links(self._extra_urls())]
        for p in self.plugins:
            if isinstance(p, plugins.Summarises):
                self.report.notes.append(f"{p.name}: {p.report()}")
        self.report.seconds = time.perf_counter() - started
        return self.report

    def _convert(self, page: Page) -> None:
        for p in self.plugins:
            p.before_convert(page)
        page.convert(self.config)
        for p in self.plugins:
            p.after_convert(page)

    @staticmethod
    def _run(job: Job) -> tuple[str, str]:
        name, render = job
        try:
            return name, render()
        except QuillError as e:
            e.add_note(f"while rendering {name}")
            raise

    def _jobs(self) -> Iterator[Job]:
        """Everything to render: a file name and what makes its text."""
        for page in self.site.pages:
            self.report.kinds["page"] += 1
            yield str(page.output), partial(self.render_page, page)
            for alias in page.aliases:
                self.report.kinds["alias"] += 1
                yield alias.strip("/") + "/index.html", partial(self._redirect, page.url)
        for section in self.site.sections.values():
            if section.index is None:
                yield from self._list(section.title, section.pages, section.url)
        for taxonomy in self.config.taxonomies:
            terms = self.site.terms(taxonomy)
            if not terms:
                continue
            values = {"title": taxonomy.capitalize(), "terms": terms, "taxonomy": taxonomy}
            yield f"{taxonomy}/index.html", partial(self.env.render, "terms.html", values)
            for term, pages in terms.items():
                yield from self._list(f"{taxonomy[:-1].capitalize()}: {term.name}", pages, term.url)

    def _list(self, title: str, pages: list[Page], url: str) -> Iterator[Job]:
        for part in Paginator(pages, self.config.paginate, url):
            self.report.kinds["list"] += 1
            name = part.url.strip("/") + "/index.html"
            yield name, lambda part=part: self.env.render("list.html", title=title, part=part)

    def _redirect(self, url: str) -> str:
        return f'<!doctype html><meta http-equiv="refresh" content="0; url={self._url(url)}">\n'

    def render_page(self, page: Page) -> str:
        if not self.env.exists(page.template):
            raise TemplateError(f"there is no template '{page.template}'", path=page.source)
        return self.env.render(page.template, page=page, content=Markup(page.html), title=page.title)

    def _extra_urls(self) -> list[str]:
        urls = [s.url for s in self.site.sections.values()]
        for taxonomy in self.config.taxonomies:
            urls += [f"/{taxonomy}/", *(t.url for t in self.site.terms(taxonomy))]
        static = self.root / "static"
        urls += ["/" + f.relative_to(static).as_posix() for f in static.rglob("*") if f.is_file()]
        return urls

    def _extras(self, done: list[str]) -> None:
        latest = [p for p in self.site.regular if p.date][:20]
        files = {
            "feed.xml": feeds.rss(self.config, latest, self.now),
            "feed.json": feeds.json_feed(self.config, latest),
            "sitemap.xml": feeds.sitemap(self.config, [(p.url, p.date) for p in self.site.pages]),
            "search.json": feeds.search_index(self.site),
        }
        for p in self.plugins:
            files |= p.finish(self.site)
        for name in files.keys() & set(done):
            raise QuillError(f"{name} would be written twice")
        for name, text in sorted(files.items()):
            self._write(name, text.encode())

    def _write(self, name: str, data: bytes) -> None:
        target = self.output / name
        self.report.size += len(data)
        if not self.cache.changed(name, data, target):
            self.report.unchanged += 1
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        self.report.written += 1
        log.debug("wrote %s, %d bytes", name, len(data))

    def _static(self) -> None:
        static = self.root / "static"
        for source in sorted(static.rglob("*")):
            if not source.is_file() or source.name.startswith("."):
                continue
            name = source.relative_to(static).as_posix()
            target = self.output / name
            if self.cache.changed(name, source.read_bytes(), target):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                self.report.written += 1
            else:
                self.report.unchanged += 1

    def _remove_stale(self) -> None:
        for name in self.cache.stale():
            (self.output / name).unlink(missing_ok=True)
            self.report.removed += 1
            log.info("removed %s", name)
