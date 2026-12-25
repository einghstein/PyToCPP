"""The command line: runs files, single statements or an interactive prompt."""
from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import sys
import time
from datetime import date
from typing import Iterable, Optional, Sequence, TextIO

from . import __version__
from .database import Database, Result
from .errors import DatabaseError
from .values import Value


def cell(value: Value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def format_table(result: Result) -> str:
    """A table with borders; numbers stand on the right."""
    texts = [[cell(value) for value in row] for row in result.rows]
    widths = [max([len(title), *(len(row[i]) for row in texts)]) for i, title in enumerate(result.columns)]
    numeric = [all(row[i] is None or isinstance(row[i], (int, float)) for row in result.rows)
               for i in range(len(result.columns))]
    line = "+".join("-" * (width + 2) for width in widths).join("++")

    def show(cells: Iterable[str], right: Sequence[bool]) -> str:
        parts = (f" {text:>{width}} " if r else f" {text:<{width}} "
                 for text, width, r in zip(cells, widths, right))
        return "|" + "|".join(parts) + "|"

    lines = [line, show(result.columns, [False] * len(widths)), line]
    lines += [show(row, numeric) for row in texts]
    if texts:
        lines.append(line)
    count = len(result.rows)
    lines.append(f"({count} row{'s' if count != 1 else ''})")
    return "\n".join(lines)


def format_csv(result: Result) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(result.columns)
    writer.writerows(result.rows)
    return buffer.getvalue().rstrip("\n")


def format_json(result: Result) -> str:
    def plain(value):
        if isinstance(value, date):
            return value.isoformat()
        raise TypeError(f"cannot write {type(value).__name__}")
    return json.dumps(result.dicts(), default=plain, indent=2)


FORMATS = {"table": format_table, "csv": format_csv, "json": format_json}


class Shell:
    prompt = "minidb> "
    more = "   ...> "

    def __init__(self, database: Database, style: str = "table", timing: bool = False,
                 out: Optional[TextIO] = None):
        self.database = database
        self.style = style
        self.timing = timing
        self.out = out or sys.stdout
        self.failures = 0

    def print(self, *parts: object) -> None:
        print(*parts, file=self.out)

    def run_sql(self, sql: str) -> bool:
        start = time.perf_counter()
        try:
            result = self.database.execute(sql)
        except DatabaseError as error:
            self.failures += 1
            self.print(f"{type(error).__name__}: {error}")
            return False
        if result.columns:
            self.print(FORMATS[self.style](result))
        elif result.message:
            self.print(result.message)
        if self.timing:
            self.print(f"{(time.perf_counter() - start) * 1000:.1f} ms")
        return True

    def command(self, line: str) -> bool:
        """A line that starts with a dot. Returns False to leave."""
        name, *arguments = line.split()
        match name, arguments:
            case (".quit" | ".exit"), _:
                return False
            case ".tables", []:
                for table in self.database.tables.values():
                    self.print(f"{table.name} ({len(table)} rows)")
            case ".schema", [table_name]:
                if (found := self.database.tables.get(table_name)) is None:
                    self.print(f"no such table: {table_name}")
                    return True
                for column in found.columns:
                    marks = [text for flag, text in ((column.primary_key, "primary key"),
                                                     (column.unique and not column.primary_key, "unique"),
                                                     (column.not_null and not column.primary_key, "not null"))
                             if flag]
                    self.print(f"  {column.name:<12}{column.type.name:<9}{', '.join(marks)}".rstrip())
            case ".mode", [style] if style in FORMATS:
                self.style = style
            case ".save", [path]:
                self.print(f"{self.database.save(path)} bytes written")
            case _:
                self.print(f"unknown command: {line}")
        return True

    def run_lines(self, lines: Iterable[str], interactive: bool = False) -> None:
        pending: list[str] = []
        if interactive:
            print(self.prompt, end="", flush=True)
        for line in lines:
            line = line.rstrip("\n")
            if not pending and line.startswith("."):
                if not self.command(line):
                    break
            elif line.strip() or pending:
                pending.append(line)
                if line.rstrip().endswith(";"):
                    self.run_sql("\n".join(pending))
                    pending.clear()
            if interactive:
                print(self.more if pending else self.prompt, end="", flush=True)
        if pending:
            self.run_sql("\n".join(pending))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="minidb", description="A small SQL database.")
    parser.add_argument("database", nargs="?", help="database file (default: only in memory)")
    parser.add_argument("-c", "--command", action="append", default=[], metavar="SQL",
                        help="run this statement; may be given several times")
    parser.add_argument("-f", "--file", type=argparse.FileType("r"), help="run the statements in a file")
    parser.add_argument("-m", "--mode", choices=sorted(FORMATS), default="table", help="output format")
    parser.add_argument("-t", "--time", action="store_true", help="show how long statements take")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="say more; -vv for everything")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    options = build_parser().parse_args(argv)
    levels = {0: logging.ERROR, 1: logging.INFO}
    logging.basicConfig(level=levels.get(options.verbose, logging.DEBUG), stream=sys.stdout,
                        format="[%(levelname)s] %(name)s: %(message)s", force=True)
    try:
        database = Database(options.database)
    except (DatabaseError, OSError) as error:
        print(f"cannot open {options.database}: {error}", file=sys.stderr)
        return 2
    shell = Shell(database, options.mode, options.time)
    for sql in options.command:
        shell.run_sql(sql)
    if options.file:
        with options.file as file:
            shell.run_lines(file)
    elif not options.command:
        shell.run_lines(sys.stdin, interactive=sys.stdin.isatty())
    if database.path is not None:
        database.save()
    return 1 if shell.failures else 0
