"""The command line: build, check, new, show."""
from __future__ import annotations

import argparse
import logging
import sys
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Sequence

from . import __version__, markdown
from .builder import Builder
from .config import SiteConfig
from .errors import QuillError
from .markdown.blocks import slugify

log = logging.getLogger("quill")

_SKELETON = """\
    ---
    title: {title}
    date: {date:%Y-%m-%d}
    draft: true
    tags: []
    ---

    Write here.
    """


def _date(text: str) -> datetime:
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date: {text!r}") from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quill", description="Turns Markdown files into a web site.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="say more; twice for every file")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    build = commands.add_parser("build", help="write the site")
    build.add_argument("root", type=Path, nargs="?", default=Path("."), help="folder of the site (default: here)")
    build.add_argument("-o", "--output", type=Path, help="where to write (default: ROOT/public)")
    build.add_argument("-j", "--jobs", type=int, default=4, metavar="N", help="threads (default: %(default)s)")
    build.add_argument("--drafts", action="store_true", help="with the drafts")
    build.add_argument("--full", action="store_true", help="write every file again")
    build.add_argument("--now", type=_date, metavar="DATE", help="pretend that it is this day")
    build.set_defaults(run=run_build)

    check = commands.add_parser("check", help="show the settings and the pages")
    check.add_argument("root", type=Path, nargs="?", default=Path("."))
    check.set_defaults(run=run_check)

    new = commands.add_parser("new", help="start a page")
    new.add_argument("path", type=Path, help="folder for the page")
    new.add_argument("title", nargs="+")
    new.add_argument("--date", type=_date, default=None)
    new.set_defaults(run=run_new)

    show = commands.add_parser("show", help="convert one Markdown file, or the standard input")
    show.add_argument("file", nargs="?", type=argparse.FileType("r", encoding="utf-8"), default=sys.stdin)
    show.add_argument("--toc", action="store_true", help="the headings instead of the HTML")
    show.set_defaults(run=run_show)
    return parser


def run_build(args: argparse.Namespace) -> int:
    builder = Builder(args.root, args.output or args.root / "public", jobs=args.jobs, drafts=args.drafts,
                      incremental=not args.full, now=args.now)
    report = builder.build()
    print(report)
    for note in report.notes:
        print("  " + note)
    for link in report.broken:
        print(f"broken link: {link}", file=sys.stderr)
    log.info("%d bytes in %.2f s", report.size, report.seconds)
    return 1 if report.broken else 0


def run_check(args: argparse.Namespace) -> int:
    from .content import Site

    config = SiteConfig.load(args.root / "quill.toml")
    for line in config.describe():
        print(textwrap.shorten(line, 100))
    site = Site(config, args.root)
    site.load(drafts=True)
    width = max((len(p.url) for p in site.pages), default=0)
    for page in sorted(site.pages, key=lambda p: p.url):
        when = f"{page.date:%Y-%m-%d}" if page.date else "-" * 10
        tags = " ".join(f"#{t}" for t in page.terms.get("tags", []))
        print(f"{page.url:<{width}}  {when}  {page.title}{' (draft)' if page.draft else ''}  {tags}".rstrip())
    print(f"{len(site.pages)} pages in {len(site.sections)} sections; data: {', '.join(site.data) or 'none'}")
    return 0


def run_new(args: argparse.Namespace) -> int:
    title = " ".join(args.title)
    when = args.date or datetime.now()
    path = args.path / f"{when:%Y-%m-%d}-{slugify(title)}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(textwrap.dedent(_SKELETON).format(title=title, date=when))
    except FileExistsError:
        raise QuillError("exists already", path=str(path)) from None
    print(path)
    return 0


def run_show(args: argparse.Namespace) -> int:
    with args.file as f:
        result = markdown.render(f.read())
    if not args.toc:
        sys.stdout.write(result.html)
        return 0

    def outline(entries: list[markdown.TocEntry], depth: int = 0) -> None:
        for entry in entries:
            print(f"{'  ' * depth}- {entry.title} (#{entry.anchor})")
            outline(entry.children, depth + 1)

    outline(result.toc)
    print(f"{result.words} words, {len(result.links)} links")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    level = {0: logging.WARNING, 1: logging.INFO}.get(args.verbose, logging.DEBUG)
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s", stream=sys.stdout)
    try:
        return args.run(args)
    except QuillError as e:
        print(f"quill: {e}", file=sys.stderr)
        for note in getattr(e, "__notes__", []):
            print(f"  {note}", file=sys.stderr)
        return 2
