"""Commands that forge runs itself: they start with "@" and work everywhere."""
from __future__ import annotations

import io
import os
import shutil
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from string import Template
from typing import Callable, Mapping

from .errors import CommandFailed
from .files import expand


@dataclass
class Workplace:
    root: Path
    variables: Mapping[str, str]

    def resolve(self, name: str) -> Path:
        path = self.root / name
        if os.path.relpath(path, self.root).startswith(".."):
            raise CommandFailed(name, "outside of the project")
        return path

    def target(self, name: str) -> Path:
        path = self.resolve(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path


Handler = Callable[[Workplace, list[str]], None]
_handlers: dict[str, tuple[Handler, int, str]] = {}


def command(name: str, least: int, usage: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        _handlers["@" + name] = (handler, least, usage)
        return handler
    return register


@command("echo", 0, "WORD...")
def _echo(place: Workplace, args: list[str]) -> None:
    print(*args)


@command("write", 2, "FILE LINE...")
def _write(place: Workplace, args: list[str]) -> None:
    name, *lines = args
    place.target(name).write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    print(f"wrote {len(lines)} line{'s' if len(lines) != 1 else ''} to {name}")


@command("copy", 2, "FROM... TO")
def _copy(place: Workplace, args: list[str]) -> None:
    *sources, to = args
    names = expand(str(place.root), sources)
    if not names:
        raise CommandFailed("@copy", f"nothing matches {' '.join(sources)}")
    for name in names:
        target = place.target(os.path.join(to, os.path.basename(name)) if to.endswith("/") else to)
        shutil.copyfile(place.resolve(name), target)
        print(f"{name} -> {target.relative_to(place.root)}")


@command("concat", 2, "TO FROM...")
def _concat(place: Workplace, args: list[str]) -> None:
    to, *sources = args
    with place.target(to).open("w", encoding="utf-8") as out:
        for name in expand(str(place.root), sources):
            text = place.resolve(name).read_text(encoding="utf-8")
            out.write(text if text.endswith("\n") or not text else text + "\n")
    print(f"{to}: {place.resolve(to).stat().st_size} bytes")


@command("render", 2, "TEMPLATE TO [NAME=VALUE...]")
def _render(place: Workplace, args: list[str]) -> None:
    source, to, *pairs = args
    values = dict(place.variables)
    values.update(pair.split("=", 1) for pair in pairs)
    template = Template(place.resolve(source).read_text(encoding="utf-8"))
    unknown = [name for name in template.get_identifiers() if name not in values]
    if unknown:
        raise CommandFailed("@render", f"no value for {', '.join(unknown)}")
    place.target(to).write_text(template.substitute(values), encoding="utf-8")
    print(f"rendered {to}")


@command("count", 1, "FILE...")
def _count(place: Workplace, args: list[str]) -> None:
    total = [0, 0]
    names = expand(str(place.root), args)
    for name in names:
        text = place.resolve(name).read_text(encoding="utf-8")
        lines, words = text.count("\n"), len(text.split())
        total[0] += lines
        total[1] += words
        print(f"{lines:6} {words:6} {name}")
    if len(names) > 1:
        print(f"{total[0]:6} {total[1]:6} together")


@command("fail", 0, "[REASON...]")
def _fail(place: Workplace, args: list[str]) -> None:
    raise CommandFailed("@fail", " ".join(args) or "as asked")


def run(place: Workplace, words: tuple[str, ...]) -> str:
    """Runs one command; what it printed."""
    name, *args = words
    try:
        handler, least, usage = _handlers[name]
    except KeyError:
        raise CommandFailed(name, f"unknown command; there are {', '.join(sorted(_handlers))}") from None
    if len(args) < least:
        raise CommandFailed(name, f"usage: {name} {usage}")
    printed = io.StringIO()
    try:
        with redirect_stdout(printed):
            handler(place, args)
    except CommandFailed as e:
        e.output = printed.getvalue()
        raise
    except (OSError, UnicodeError) as e:
        raise CommandFailed(name, str(e).replace(str(place.root) + os.sep, ""), printed.getvalue()) from e
    return printed.getvalue()


def usages() -> list[tuple[str, str]]:
    return sorted((name, usage) for name, (_, _, usage) in _handlers.items())
