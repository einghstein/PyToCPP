"""The methods of a compiled pattern as values, called with values of any type and with keywords."""
import re
from typing import Protocol


class MatchFunc(Protocol):
    def __call__(self, string: str, pos: int = ..., endpos: int = ...) -> "re.Match[str] | None": ...


def _compile(pattern: str) -> MatchFunc:
    return re.compile(pattern, re.IGNORECASE).match


def finder(pattern):
    return re.compile(pattern).search


sub_simple = re.compile(r"\\(.)").sub
sub_code = re.compile(r"\\([0-9a-f]{2})", re.I).sub


def replace_code(match):
    return chr(int(match.group(1), 16))


def clean(value):
    value = sub_code(replace_code, value)
    return sub_simple(lambda m: m.group(1), value)


space = _compile(r"[ \t]+")
table = {"x": _compile("x+"), "y": _compile("y")}
m = space("a  b", pos=1)
assert m is not None
print(m.span(), space("a  b"), table["x"]("aXx", 1), table["y"]("xyy", 1, 1))
print(clean(r"\41\-b\\"), [clean(x) for x in ("a", r"\q")], finder("b+")("abba").group(), finder("z")("abba"))
