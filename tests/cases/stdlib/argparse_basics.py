"""argparse: positionals, options, help and errors."""
import argparse

parser = argparse.ArgumentParser(prog="tool", description="Copies files about.", epilog="Have fun.")
parser.add_argument("source", help="where from")
parser.add_argument("targets", nargs="*", default=["."], help="where to")
parser.add_argument("-n", "--count", type=int, default=3, metavar="N", help="how often (default: %(default)s)")
parser.add_argument("-v", "--verbose", action="count", default=0)
parser.add_argument("--mode", choices=["fast", "slow"], default="fast")
parser.add_argument("--ratio", type=float)
parser.add_argument("--no-color", dest="color", action="store_false")
parser.add_argument("--version", action="version", version="%(prog)s 2.1")

print(parser.format_help())


def attempt(line: str) -> None:
    try:
        args = parser.parse_args(line.split())
    except SystemExit as e:
        print("exit", e.code)
        return
    print(args)
    if args.verbose > 1:
        print("deep", args.count * 2, args.source.upper(), [t + "/" for t in args.targets])


for line in ("a", "a b c -vv -n 7", "a --mode slow --ratio 0.5 --no-color", "--count=x a", "", "a --mode odd",
             "a -h", "--version", "a --ver", "a -n", "a --unknown 5"):
    print(">", line)
    attempt(line)
