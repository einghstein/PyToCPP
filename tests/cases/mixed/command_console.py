"""A small command console: commands found by name, levels, handlers and reports."""
from __future__ import annotations
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from enum import Enum, IntEnum
from functools import lru_cache, partial, reduce, wraps
from typing import Any, Callable, Iterator, NamedTuple, Optional


class Level(IntEnum):
    LOW = 1
    MID = 5
    HIGH = 9


class Kind(str, Enum):
    TASK = "task"
    BUG = "bug"
    IDEA = "idea"


class ConsoleError(Exception):
    def __init__(self, message: str, *, line: int = 0) -> None:
        super().__init__(message)
        self.line = line

    def __str__(self) -> str:
        return f"line {self.line}: {self.args[0]}" if self.line else str(self.args[0])


class UnknownCommand(ConsoleError, LookupError):
    pass


class Entry(NamedTuple):
    number: int
    text: str


@dataclass(order=True)
class Ticket:
    level: Level
    number: int = field(compare=True)
    title: str = field(compare=False)
    kind: Kind = field(default=Kind.TASK, compare=False)
    tags: set[str] = field(default_factory=set, compare=False, repr=False)
    done: bool = field(default=False, compare=False)

    @property
    def label(self) -> str:
        return "{kind}#{n:03d}".format(kind=self.kind.value.upper(), n=self.number)


CALLS: dict[str, int] = defaultdict(int)


def logged(func):
    @wraps(func)
    def wrapper(self, *args):
        CALLS[func.__name__] += 1
        self.log.append(Entry(len(self.log) + 1, f"{func.__name__}({', '.join(map(repr, args))})"))
        return func(self, *args)
    return wrapper


class Console:
    ALIASES = {"a": "add", "ls": "list", "x": "done"}
    WORD = re.compile(r'"([^"]*)"|(\S+)')

    def __init__(self) -> None:
        self.tickets: dict[int, Ticket] = {}
        self.log: list[Entry] = []
        self._next = 1

    def split(self, line: str) -> list[str]:
        return [m.group(1) if m.group(1) is not None else m.group(2) for m in self.WORD.finditer(line)]

    def run(self, line: str, where: int = 0) -> str:
        words = self.split(line)
        if not words:
            return ""
        name = self.ALIASES.get(words[0], words[0])
        method = getattr(self, f"do_{name}", None)
        if method is None:
            near = [m[3:] for m in ("do_add", "do_list", "do_done", "do_tag", "do_stats") if m[3:].startswith(name[0])]
            raise UnknownCommand(f"no command {name!r}" + (f", did you mean {' or '.join(near)}?" if near else ""), line=where)
        try:
            return method(*words[1:])
        except (ValueError, KeyError) as e:
            raise ConsoleError(f"{name}: {type(e).__name__}: {e}", line=where) from e

    @logged
    def do_add(self, title, level="low", kind="task"):
        ticket = Ticket(Level[level.upper()], self._next, title, Kind(kind))
        self.tickets[self._next] = ticket
        self._next += 1
        return f"added {ticket.label}"

    @logged
    def do_done(self, number):
        old = self.tickets[int(number)]
        self.tickets[old.number] = replace(old, done=True)
        return f"{old.label} closed"

    @logged
    def do_tag(self, number, *tags):
        ticket = self.tickets[int(number)]
        ticket.tags |= {t.lower().strip("#") for t in tags}
        return f"{ticket.label}: {', '.join(sorted(ticket.tags))}"

    @logged
    def do_list(self, *kinds):
        chosen = sorted((t for t in self.tickets.values() if not kinds or t.kind in kinds), reverse=True)
        return "\n".join(f"{'x' if t.done else ' '} {t.label:<9}|{t.title:^14.14}|{t.level:>2}" for t in chosen) or "(nothing)"

    @logged
    def do_stats(self):
        by: dict[Kind, list[Ticket]] = defaultdict(list)
        for t in self.tickets.values():
            by[t.kind].append(t)
        row = "{name:.<6}{count:>3} {share:6.1%}"
        return "\n".join(row.format_map({"name": k.value, "count": len(v), "share": len(v) / len(self.tickets)})
                         for k, v in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0].value)))


def dump(console: Console) -> str:
    rows = [{"n": t.number, "title": t.title, "kind": t.kind, "level": t.level, "tags": sorted(t.tags), "done": t.done}
            for t in console.tickets.values()]
    return json.dumps(rows, indent=1)


def weight(ticket: Ticket) -> int:
    match ticket:
        case Ticket(done=True):
            return 0
        case Ticket(kind=Kind.BUG, level=Level.HIGH | Level.MID as level):
            return level * 3
        case Ticket(level=level) if level > Level.LOW:
            return level * 2
        case _:
            return 1


@lru_cache(maxsize=None)
def ways(n: int, step: int = 2) -> int:
    return 1 if n < step else ways(n - 1, step) + ways(n - step, step)


def pages(text: str, size: int) -> Iterator[tuple[int, str]]:
    lines = text.splitlines()
    for page, start in enumerate(range(0, len(lines), size), 1):
        yield page, " / ".join(s.strip() for s in lines[start:start + size])


SCRIPT = '''
add "Fix the door" high bug
a "Paint walls" mid
add "Moon base" low idea
a "Leaky roof over the long hall" mid bug
tag 1 #Wood urgent #wood
x 2

ls
list bug
stats
done 77
add "Bad level" huge
add
lisst
fly away
tag two x
'''


def main() -> None:
    console = Console()
    failures: dict[str, int] = {}
    for where, line in enumerate(SCRIPT.splitlines()):
        try:
            out = console.run(line, where)
            if out:
                print(f"> {line}\n{out}")
        except UnknownCommand as e:
            failures["unknown"] = failures.get("unknown", 0) + 1
            print("??", e, isinstance(e, LookupError), e.line)
        except ConsoleError as e:
            failures["bad"] = failures.get("bad", 0) + 1
            print("!!", e, "<-", type(e.__cause__).__name__)
        except TypeError as e:
            print("TypeError", "missing 1 required positional argument" in str(e))
    print(failures, dict(CALLS))
    text = dump(console)
    print(text[:150].replace("\n", " "))
    back = json.loads(text)
    print([(row["n"], Kind(row["kind"]).name, Level(row["level"]).name) for row in back])
    print([weight(t) for t in console.tickets.values()], max(console.tickets.values()).title, min(console.tickets.values()))
    print([f"{e.number}:{e.text}" for e in console.log[-3:]], console.log[0], console.log[0]._asdict())
    for page, content in pages(console.run("ls"), 3):
        print(page, content)
    binary = partial(int, base=2)
    shorten: Callable[[float], float] = partial(round, ndigits=2)
    by_level = partial(sorted, key=lambda t: (t.level, -t.number))
    print(binary("1011"), shorten(3.14159), [t.number for t in by_level(console.tickets.values())], reduce(lambda a, b: a * b, Level), ways(30), ways(12, 3), ways.cache_info().hits)
    found: Optional[Ticket] = next((t for t in console.tickets.values() if "urgent" in t.tags), None)
    print(found, found and found.label, Kind.BUG in ("bug", "idea"), "bug" == Kind.BUG, Level.HIGH > 8, f"{Kind.BUG.value:>5}|{Level.MID:03d}")


main()
