"""Functions chosen with set_defaults(), in subcommands."""
import argparse


def build(args: argparse.Namespace) -> int:
    print("build", args.source, args.verbose)
    return 1


def check(args: argparse.Namespace) -> int:
    print("check", args.verbose)
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tool")
    p.add_argument("-v", "--verbose", action="count", default=0)
    commands = p.add_subparsers(dest="command", required=True, metavar="COMMAND")
    b = commands.add_parser("build", help="b")
    b.add_argument("source")
    b.set_defaults(run=build)
    c = commands.add_parser("check", help="c")
    c.set_defaults(run=check)
    return p


for argv in (["-v", "build", "x"], ["check"]):
    args = parser().parse_args(argv)
    print(args.command, hasattr(args, "run"), args.run(args))
