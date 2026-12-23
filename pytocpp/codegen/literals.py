"""C++ spellings of Python constants."""
from __future__ import annotations

import math

from ..types import BOOL, FLOAT, INT, NONE, STR, Type
from .writer import P_UNARY, Ex

_ESCAPES = {"\n": "\\n", "\t": "\\t", "\r": "\\r", '"': '\\"', "\\": "\\\\"}
_BYTE_ESCAPES = {ord(ch): escape for ch, escape in _ESCAPES.items()}


def string_literal(text: str) -> str:
    """A C++ string literal holding the UTF-8 encoding of ``text``."""
    out: list[str] = []
    for ch in text:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif ch.isprintable():
            out.append(ch)
        else:
            out.extend(f"\\{byte:03o}" for byte in ch.encode("utf-8", "surrogatepass"))
    return '"' + "".join(out).replace("??", '?""?') + '"'


def bytes_literal(value: bytes) -> str:
    """The C++ for ``b"..."``: one shared object for each short literal."""
    # Three octal digits end an escape, whatever follows.
    text = "".join(_BYTE_ESCAPES.get(c) or (chr(c) if 32 <= c < 127 else f"\\{c:03o}")
                   for c in value).replace("??", '?""?')
    return f'py::b<"{text}">()' if len(value) <= 80 else f'py::Bytes("{text}")'


def int_literal(value: int) -> Ex:
    if -(2**63) < value < 2**63:
        return Ex(str(value), INT, P_UNARY if value < 0 else 16, raw=True)
    return Ex(f'py::Int::parse("{value}")', INT)


def float_literal(value: float) -> Ex:
    if math.isinf(value) or math.isnan(value):
        name = "infinity" if math.isinf(value) else "quiet_NaN"
        sign = "-" if value < 0 else ""
        return Ex(f"{sign}std::numeric_limits<double>::{name}()", FLOAT,
                  P_UNARY if sign else 16)
    return Ex(repr(value), FLOAT, P_UNARY if value < 0 else 16)


def constant(value: object, ty: Type | None = None) -> Ex | None:
    """The literal for a constant, or None when C++ has nothing like it.  ``ty``: for bytes."""
    if value is None:
        return Ex("py::None", NONE)
    if isinstance(value, bool):
        return Ex("true" if value else "false", BOOL)
    if isinstance(value, int):
        return int_literal(value)
    if isinstance(value, float):
        return float_literal(value)
    if isinstance(value, str):
        return Ex(string_literal(value), STR, raw=True)
    if isinstance(value, bytes) and ty is not None:
        return Ex(bytes_literal(value), ty)
    return None
