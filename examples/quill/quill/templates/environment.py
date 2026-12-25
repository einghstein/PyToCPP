"""Loads templates and runs them."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Callable

from ..errors import TemplateError
from . import nodes as n
from .parser import Parser
from .scope import Scope


@dataclass
class Template:
    name: str
    body: list[n.Statement]
    blocks: dict[str, n.Block]
    parent: str | None


class Environment:
    def __init__(self, folder: Path | None = None, *, strict: bool = False, **values: Any) -> None:
        self.folder = folder
        self.strict = strict
        self.globals: dict[str, Any] = {"range": lambda *a: list(range(*a)), **values}
        self.filters: dict[str, Callable[..., Any]] = {}
        self._cache: dict[str, Template] = {}
        self._lock = RLock()
        self.loaded = 0

    def filter(self, name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Adds a filter to this environment only: @env.filter("shout")."""
        def add(function: Callable[..., Any]) -> Callable[..., Any]:
            self.filters[name] = function
            return function
        return add

    def add(self, name: str, source: str) -> Template:
        parser = Parser(source, name, set(self.filters))
        template = Template(name, parser.parse(), parser.blocks, parser.parent)
        with self._lock:
            self._cache[name] = template
            self.loaded += 1
        return template

    def get(self, name: str) -> Template:
        with self._lock:
            if (known := self._cache.get(name)) is not None:
                return known
            if self.folder is None or not (path := self.folder / name).is_file():
                raise TemplateError(f"there is no template '{name}'")
            return self.add(name, path.read_text(encoding="utf-8"))

    def exists(self, name: str) -> bool:
        return name in self._cache or self.folder is not None and (self.folder / name).is_file()

    def _chain(self, name: str) -> list[Template]:
        chain = [self.get(name)]
        while (parent := chain[-1].parent) is not None:
            if any(t.name == parent for t in chain):
                raise TemplateError(f"templates extend each other in a circle: {parent}")
            chain.append(self.get(parent))
        return chain

    def render(self, name: str, values: dict[str, Any] | None = None, /, **more: Any) -> str:
        chain = self._chain(name)
        blocks: dict[str, list[n.Block]] = {}
        for template in chain:
            for block in template.blocks.values():
                blocks.setdefault(block.name, []).append(block)
        ctx = n.Context(self, Scope(None, self.globals | (values or {}) | more), [], blocks, chain[-1].name)
        for template in chain[:-1]:                           # {% set %} and macros of the lower ones
            quiet = n.Context(self, ctx.scope, [], blocks, template.name)
            n.run_all([s for s in template.body if isinstance(s, (n.Set, n.Macro))], quiet)
        n.run_all(chain[-1].body, ctx)
        return "".join(ctx.out)

    def render_string(self, source: str, **values: Any) -> str:
        name = f"<string {len(self._cache)}>"
        self.add(name, source)
        return self.render(name, **values)
