"""Hooks into a build.  A plugin is a class with a name; the site's settings switch it on."""
from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING, Any, ClassVar, Protocol, runtime_checkable

from .errors import ConfigError
from .templates import Environment, Markup

if TYPE_CHECKING:
    from .content import Page, Site


@runtime_checkable
class Summarises(Protocol):
    def report(self) -> str: ...


class Plugin:
    name: ClassVar[str] = ""
    registry: ClassVar[dict[str, type[Plugin]]] = {}

    def __init__(self, params: dict[str, Any]) -> None:
        self.params = params

    def before_convert(self, page: Page) -> None:
        """May change page.body."""

    def after_convert(self, page: Page) -> None:
        """May change page.html."""

    def templates(self, env: Environment) -> None:
        """May add filters and names."""

    def finish(self, site: Site) -> dict[str, str]:
        """More files to write, by path."""
        return {}


def plugin(cls: type[Plugin]) -> type[Plugin]:
    Plugin.registry[cls.name] = cls
    return cls


@plugin
class Shortcodes(Plugin):
    """Replaces {{< name key="value" >}} in Markdown."""

    name = "shortcodes"
    PATTERN = re.compile(r"\{\{<\s*(\w+)((?:\s+\w+=\"[^\"]*\")*)\s*>\}\}")

    def __init__(self, params: dict[str, Any]) -> None:
        super().__init__(params)
        self.used: Counter[str] = Counter()

    def before_convert(self, page: Page) -> None:
        page.body = self.PATTERN.sub(self._replace, page.body)

    def _replace(self, found: re.Match[str]) -> str:
        name = found[1]
        values = dict(re.findall(r"(\w+)=\"([^\"]*)\"", found[2]))
        self.used[name] += 1
        match name, values:
            case "video", {"id": video, **rest}:
                title = rest.get("title", "Video")
                return f'<div class="video" data-id="{video}">{title}</div>'
            case "note", {"text": text}:
                return f'<div class="note">{text}</div>'
            case _:
                return found[0]

    def report(self) -> str:
        return ", ".join(f"{name} x{count}" for name, count in self.used.most_common()) or "nothing"


@plugin
class ExternalLinks(Plugin):
    name = "external-links"

    def after_convert(self, page: Page) -> None:
        target = self.params.get("target", "_blank")
        page.html = page.html.replace('rel="external"', f'rel="external noopener" target="{target}"')


@plugin
class WordCloud(Plugin):
    """Writes how often words are used, for a cloud on the client."""

    name = "wordcloud"

    def __init__(self, params: dict[str, Any]) -> None:
        super().__init__(params)
        self.words: Counter[str] = Counter()
        self.skip = set(params.get("skip", [])) | {"the", "and", "for", "with", "that"}

    def after_convert(self, page: Page) -> None:
        text = re.sub(r"<[^>]+>", " ", page.html)
        self.words.update(w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in self.skip)

    def templates(self, env: Environment) -> None:
        @env.filter("popular")
        def popular(n: int) -> list[tuple[str, int]]:
            return sorted(self.words.items(), key=lambda pair: (-pair[1], pair[0]))[:n]

        env.filters.setdefault("shout", lambda text, n=1: Markup(f"<b>{str(text).upper()}{'!' * n}</b>"))

    def finish(self, site: Site) -> dict[str, str]:
        lines = [f"{word},{count}" for word, count in sorted(self.words.items(), key=lambda p: (-p[1], p[0]))[:20]]
        return {"words.csv": "word,count\n" + "\n".join(lines) + "\n"}

    def report(self) -> str:
        return f"{len(self.words)} different words, {self.words.total()} in all"


def create(names: list[str], params: dict[str, Any]) -> list[Plugin]:
    out = []
    for name in names:
        try:
            cls = Plugin.registry[name]
        except KeyError:
            known = ", ".join(sorted(Plugin.registry))
            raise ConfigError(f"unknown plugin '{name}' (there are: {known})") from None
        out.append(cls(params.get(name, {})))
    return out
