"""html.escape() and html.unescape()."""
import re

from .entities import html5 as _html5

# What browsers make of the numbers 0x80 to 0x9f and some others
_REPLACED = {0x00: "\ufffd", 0x0d: "\r"}
_REPLACED.update({0x80 + i: c for i, c in enumerate(
    "\u20ac\x81\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\x8d\u017d\x8f"
    "\x90\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\x9d\u017e\u0178")})
_REFERENCE = re.compile("&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[^\t\n\f <&#;]{1,32};?)")


def escape(s: str, quote: bool = True) -> str:
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if quote:
        s = s.replace('"', "&quot;").replace("'", "&#x27;")
    return s


def _is_dropped(code: int) -> bool:
    """Control characters and those that are no characters at all."""
    return (1 <= code <= 8 or code == 0xb or 0xe <= code <= 0x1f or 0x7f <= code <= 0x9f
            or 0xfdd0 <= code <= 0xfdef or code & 0xfffe == 0xfffe)


def _character(found: re.Match[str]) -> str:
    text = found[1]
    if text[0] == "#":
        digits = text[2:].rstrip(";") if text[1] in "xX" else text[1:].rstrip(";")
        digits = digits.lstrip("0") or "0"
        if len(digits) > 9:
            return "\ufffd"
        code = int(digits, 16 if text[1] in "xX" else 10)
        if code in _REPLACED:
            return _REPLACED[code]
        if 0xd800 <= code <= 0xdfff or code > 0x10ffff:
            return "\ufffd"
        return "" if _is_dropped(code) else chr(code)
    if text in _html5:
        return _html5[text]
    for end in range(len(text) - 1, 1, -1):                   # "&notit;" is "¬it;"
        if text[:end] in _html5:
            return _html5[text[:end]] + text[end:]
    return "&" + text


def unescape(s: str) -> str:
    if "&" not in s:
        return s
    return _REFERENCE.sub(_character, s)
