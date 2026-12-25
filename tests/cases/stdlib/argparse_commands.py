"""Commands, groups, types of your own, parents and formatters."""
import argparse
import sys
from argparse import ArgumentParser, Namespace
from enum import Enum
from pathlib import Path


class Color(Enum):
    RED = "red"
    BLUE = "blue"

    def __str__(self):
        return self.value


def even(text: str) -> int:
    number = int(text)
    if number % 2:
        raise argparse.ArgumentTypeError(f"{text} is odd")
    return number


def pair(text):
    key, sep, value = text.partition("=")
    if not sep:
        raise ValueError("no =")
    return key, value


class Todo:
    def __init__(self):
        self.items: list[str] = []

    def add(self, args: Namespace) -> int:
        for name in args.names:
            self.items.append(f"{name}!" if args.urgent else name)
        return len(self.items)

    def show(self, args: Namespace) -> int:
        for i, item in enumerate(self.items[: args.limit], start=1):
            print(f"{i:>{args.width}}. {item}")
        return 0


def remove(args: argparse.Namespace) -> int:
    print("removing", args.name, args.force)
    return 1


class Both(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


class QuietParser(ArgumentParser):
    def error(self, message):
        print(f"[{self.prog}] {message}")
        raise SystemExit(9)


def build(todo: Todo) -> ArgumentParser:
    common = ArgumentParser(add_help=False)
    common.add_argument("-q", "--quiet", action="store_true", help="say less")
    parser = ArgumentParser(prog="todo", description="A list.\n  Really.", formatter_class=Both, parents=[common])
    parser.add_argument("--color", type=Color, choices=list(Color), default=Color.RED, help="of the list")
    parser.add_argument("--log", type=argparse.FileType("w"), default=None, metavar="FILE")
    commands = parser.add_subparsers(title="commands", dest="command", required=True, metavar="COMMAND")
    add = commands.add_parser("add", help="add things", aliases=["a"], parents=[common])
    add.add_argument("names", nargs="+")
    add.add_argument("-u", "--urgent", action=argparse.BooleanOptionalAction, default=False)
    add.set_defaults(func=todo.add)
    show = commands.add_parser("show", help="show them all", description="Shows everything there is on the list.")
    show.add_argument("--limit", type=int)
    show.add_argument("--width", type=even, default="4")
    show.set_defaults(func=todo.show)
    rm = commands.add_parser("remove")
    rm.add_argument("name")
    rm.add_argument("--force", "-f", action="store_const", const="yes", default="no")
    rm.set_defaults(func=remove)
    return parser


def attempt(parser: ArgumentParser, line: str) -> None:
    print(">", line)
    try:
        args = parser.parse_args(line.split())
        print(args.command, args.quiet, args.color, args.func(args))
    except SystemExit as e:
        print("exit", e.code)


todo = Todo()
parser = build(todo)
parser.print_help()
for line in ["add milk eggs", "a --urgent bread", "add --no-urgent -q x y", "show", "show --limit 2 --width 6", "show --width 3",
             "remove it -f", "remove", "", "paint", "--color blue show --limit 1", "--color green show", "show -h", "add -h", "add"]:
    attempt(parser, line)

other = QuietParser(prog="other", usage="%(prog)s [things]", epilog="Bye %(prog)s.", fromfile_prefix_chars="@")
group = other.add_argument_group("sizes", "How big it is")
group.add_argument("--size", nargs=2, type=float, metavar=("W", "H"), default=(1.0, 2.0))
group.add_argument("-D", dest="defines", action="append", type=pair, default=[], help="NAME=VALUE, %(type)s")
one = other.add_mutually_exclusive_group()
one.add_argument("--json", action="store_const", dest="style", const="json")
one.add_argument("--csv", action="store_const", dest="style", const="csv")
other.add_argument("-v", action="count")
other.add_argument("-o", "--output", type=Path, default=Path("out") / "x.txt")
other.add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
other.print_help()
other.print_usage()
with open("args.txt", "w") as f:
    f.write("--size\n3\n4.5\n-Da=1\n")
for line in ["", "--size 2 3 -vvv -D x=1 -D y=2 --json a b --csv", "--json --csv", "-D nope", "-o dir/file.py", "--size 1", "@args.txt -v", "@missing.txt"]:
    print(">", line)
    try:
        args = other.parse_args(line.split())
        print(args)
        width, height = args.size
        print(width * height, dict(args.defines), args.style or "plain", (args.v or 0) + 1, args.output.suffix, vars(args)["rest"])
    except SystemExit as e:
        print("exit", e.code)
known, unknown = other.parse_known_args(["--what", "-v"])
print(known.v, unknown)
strict = ArgumentParser(exit_on_error=False, prog="s", allow_abbrev=False)
strict.add_argument("--number", type=int, required=True)
for words in (["--number", "x"], ["--num", "1"], [], ["--number", "5"]):
    try:
        print(strict.parse_args(words))
    except argparse.ArgumentError as e:
        print("ArgumentError:", e)
print(strict.get_default("number"), Namespace(a=1) == Namespace(a=1), "a" in Namespace(a=1))
preset = Namespace(number=7, extra="kept")
print(strict.parse_args(["--number", "8"], preset) is preset, preset)
try:
    strict.add_argument("--number")
except argparse.ArgumentError as e:
    print("ArgumentError:", e)
try:
    strict.add_argument("a", required=True)
except TypeError as e:
    print("TypeError:", e)
