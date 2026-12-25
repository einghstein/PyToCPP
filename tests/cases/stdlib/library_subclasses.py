"""Parsers and handlers of your own, derived from those of the library."""
import argparse
import logging
import sys


class Parser(argparse.ArgumentParser):
    def error(self, message: str):
        print("refused:", message)
        raise ValueError(message)


class Wide(argparse.HelpFormatter):
    def __init__(self, prog: str) -> None:
        super().__init__(prog, max_help_position=40)


class Loud(logging.StreamHandler):
    def emit(self, record: logging.LogRecord) -> None:
        record.msg = str(record.msg).upper()
        super().emit(record)


parser = Parser(prog="own", formatter_class=Wide)
parser.add_argument("--a-long-option-name", type=int, help="a number", metavar="NUMBER")
print(parser.format_help())
for words in (["--a-long-option-name", "3"], ["--a-long-option-name", "x"], ["y"]):
    try:
        print(parser.parse_args(words))
    except ValueError as e:
        print("ValueError:", e)
log = logging.getLogger("own")
log.addHandler(Loud(sys.stdout))
log.warning("quiet %d", 5)
