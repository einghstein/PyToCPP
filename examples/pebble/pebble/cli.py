"""The command line."""
from __future__ import annotations

import argparse
import difflib
import io
import json
import re
import sys
from collections import Counter
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, TextIO

from . import __version__
from .code import disassemble
from .formatter import format_source
from .lexer import Lexer
from .parser import parse
from .program import Session, compile_source
from .resolver import Warning_
from .source import Problem, RuntimeProblem, Source, Span
from .tokens import Kind
from .values import Module, show
from . import nodes as n

Command = Callable[[argparse.Namespace], int]
COMMANDS: dict[str, tuple[Command, str]] = {}


def command(help: str) -> Callable[[Command], Command]:
    def register(function: Command) -> Command:
        COMMANDS[function.__name__.rstrip("_")] = function, help
        return function
    return register


def read(path: Path) -> Source:
    return Source(str(path), path.read_text(encoding="utf-8"))


@command("run a program")
def run(options: argparse.Namespace) -> int:
    session = Session(sys.stdout.write, options.args, options.budget, not options.plain)
    try:
        session.run(options.file)
    finally:
        sys.stdout.flush()
        if options.steps:
            print(f"{session.machine.steps:,} instructions", file=sys.stderr)
    return 0


@command("look for mistakes without running")
def check(options: argparse.Namespace) -> int:
    found = 0
    for path in options.files:
        source = read(path)
        warnings: list[Warning_] = []
        try:
            _, warnings = compile_source(source)
        except Problem as problem:
            print(problem.located(source).report())
            found += 1
        for warning in warnings:
            line, column = source.position(warning.span.start)
            print(f"{source.name}:{line}:{column}: {warning.message}")
        found += len(warnings)
    print("no problems" if not found else f"{found} problem{'s' * (found != 1)}")
    return int(found > 0)


@command("write programs neatly")
def fmt(options: argparse.Namespace) -> int:
    changed = broken = 0
    for path in options.files:
        source = read(path)
        try:
            text = format_source(source)
        except Problem as problem:
            print(problem.located(source).report())
            broken += 1
            continue
        if format_source(Source(source.name, text)) != text:
            raise AssertionError(f"{path}: formatting twice gives two results")
        if text == source.text:
            continue
        changed += 1
        if options.diff:
            sys.stdout.writelines(difflib.unified_diff(source.text.splitlines(True), text.splitlines(True),
                                                       f"{path} (now)", f"{path} (neat)", n=1))
        elif options.check:
            print(f"{path} is not neat")
        elif options.write:
            path.write_text(text, encoding="utf-8")
            print(f"{path} changed")
        else:
            sys.stdout.write(text)
    return int(broken > 0 or changed > 0 and (options.check or options.diff))


@command("show the bytecode")
def dis(options: argparse.Namespace) -> int:
    code, _ = compile_source(read(options.file), not options.plain)
    for i, inner in enumerate(code.inner()):
        if i:
            print()
        print(*disassemble(inner), sep="\n")
    return 0


@command("show the words of a program")
def tokens(options: argparse.Namespace) -> int:
    source = read(options.file)
    counts: Counter[Kind] = Counter()
    for token in Lexer(source):
        line, column = source.position(token.span.start)
        value = "" if token.value is None else f"  {token.value!r}"
        if options.all:
            print(f"{line:>4}:{column:<3} {token.kind.name:<9}{token.text!r}{value}")
        counts[token.kind] += 1
    for kind, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].value)):
        print(f"{kind.shown:<12} {count:>5}")
    return 0


def as_data(node: Any) -> Any:
    """A syntax tree as lists and dictionaries, for JSON."""
    if isinstance(node, Span):
        return f"{node.start}-{node.end}"
    if isinstance(node, n.Variable):
        return node.name
    if is_dataclass(node):
        data = {"node": type(node).__name__}
        for field in fields(node):
            value = getattr(node, field.name)
            if value not in (None, [], "", False):
                data[field.name] = as_data(value)
        return data
    if isinstance(node, (list, tuple)):
        return [as_data(item) for item in node]
    return node


@command("show the syntax tree as JSON")
def tree(options: argparse.Namespace) -> int:
    json.dump(as_data(parse(read(options.file))), sys.stdout, indent=options.indent)
    print()
    return 0


@command("count what a program does")
def profile(options: argparse.Namespace) -> int:
    session = Session(io.StringIO().write, budget=options.budget)
    counts = session.profile()
    try:
        session.run(options.file)
    except RuntimeProblem as problem:
        if problem.kind != "budget":
            raise
        print(problem.message)
    total = sum(counts.values())
    functions: Counter[str] = Counter()
    operations: Counter[str] = Counter()
    for (function, operation), count in counts.items():
        functions[function] += count
        operations[operation] += count
    for title, table in (("function", functions), ("instruction", operations)):
        print(f"{title:<20}{'count':>10}{'share':>8}")
        for name, count in table.most_common(options.top):
            print(f"{name:<20}{count:>10,}{count / total:>8.1%} {'#' * round(30 * count / total)}")
        print()
    print(f"{total:,} instructions, {len(functions)} functions")
    return 0


@command("run the programs of a folder and compare what they print")
def test(options: argparse.Namespace) -> int:
    """`# prints: text` and `# fails: text` in a program say what has to come out."""
    failed = 0
    files = sorted(options.folder.glob("**/*.pb"))
    for path in files:
        source = read(path)
        wanted = [m[1] for m in re.finditer(r"# prints: ?(.*)$", source.text, re.MULTILINE)]
        failure = re.search(r"# fails: ?(.*)$", source.text, re.MULTILINE)
        out = io.StringIO()
        message = ""
        try:
            Session(out.write, budget=options.budget).run(path)
        except Problem as problem:
            message = problem.message
        lines = out.getvalue().splitlines()
        good = lines == wanted if wanted else True
        good = good and (failure[1] in message if failure is not None else not message)
        failed += not good
        print(f"{'ok' if good else 'FAILED':<7}{path.relative_to(options.folder)}" + (f" ({len(lines)} lines)" if good else ""))
        if options.show:
            print(*(f"     | {line}" for line in lines), sep="\n")
        if not good:
            if message:
                print(f"       {message}")
            for line in difflib.ndiff(wanted, lines):
                if not line.startswith(("  ", "?")):
                    print(f"       {line}")
    print(f"{len(files) - failed} of {len(files)} passed")
    return int(failed > 0)


@command("type a program line by line")
def repl(options: argparse.Namespace) -> int:
    known: dict[str, n.Variable] = {}
    session = Session(sys.stdout.write)
    module = Module("input")
    print(f"Pebble {__version__}, end with an empty line")
    number, text = 0, ""
    while True:
        print("... " if text else "> ", end="", flush=True)
        line = sys.stdin.readline()
        if not line.strip() and not text:
            print()
            return 0
        text += line
        if line.strip() and text.count("{") > text.count("}"):
            continue
        number += 1
        source, text = Source(f"<input {number}>", text), ""
        try:
            block = parse(source)
            shown = block.body and isinstance(block.body[-1], n.Do)
            if shown:                                         # _ = value
                source = Source(source.name, source.text[:block.body[-1].span.start] + "let _ = " + source.text[block.body[-1].span.start:])
            known.pop("_", None)
            code, _ = compile_source(source, known=known)
            session.machine.execute(code, module)
            if shown and module.values["_"] is not None:
                print(show(module.values["_"], True))
        except Problem as problem:
            print(problem.located(source).report())


def arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pebble", description="A small programming language.")
    parser.add_argument("--version", action="version", version=f"pebble {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    made = {name: commands.add_parser(name, help=text, description=text) for name, (_, text) in COMMANDS.items()}
    for name in ("run", "dis", "tokens", "tree", "profile"):
        made[name].add_argument("file", type=Path)
    for name in ("check", "fmt"):
        made[name].add_argument("files", type=Path, nargs="+")
    for name in ("run", "profile", "test"):
        made[name].add_argument("--budget", type=int, default=0, metavar="N", help="stop after so many instructions")
    for name in ("run", "dis"):
        made[name].add_argument("--plain", action="store_true", help="do not compute anything early")
    made["run"].add_argument("--steps", action="store_true", help="say how many instructions ran")
    made["run"].add_argument("args", nargs="*", help="for the program: its list `args`")
    made["tokens"].add_argument("--all", action="store_true", help="every word, not only how many")
    made["tree"].add_argument("--indent", type=int, default=2)
    made["profile"].add_argument("--top", type=int, default=5)
    made["test"].add_argument("folder", type=Path)
    made["test"].add_argument("--show", action="store_true", help="also what the programs print")
    how = made["fmt"].add_mutually_exclusive_group()
    how.add_argument("--check", action="store_true", help="only say which files are not neat")
    how.add_argument("--diff", action="store_true", help="show what would change")
    how.add_argument("--write", action="store_true", help="change the files")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    options = arguments().parse_args(argv)
    function, _ = COMMANDS[options.command]
    err: TextIO = sys.stderr
    try:
        return function(options)
    except Problem as problem:
        print(problem.report(), file=err)
    except (OSError, UnicodeDecodeError) as error:
        print(f"pebble: {error}", file=err)
    return 1
