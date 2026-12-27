"""traceback: exceptions as text.  The lines of the program are missing, because C++ does not know them.

Not here: everything about stacks (extract_tb(), print_stack()...), TracebackException, limit.
"""
from __future__ import annotations

import sys
from typing import Any

from _logging import current_exception, exception_line, exception_text


def format_exception(exc: Any, value: Any = None, tb: Any = None) -> list[str]:
    e = exc if isinstance(exc, BaseException) else value
    return [line + "\n" for line in exception_text(e).split("\n")]


def format_exception_only(exc: Any, value: Any = None) -> list[str]:
    e = exc if isinstance(exc, BaseException) else value
    return [exception_line(e)]


def format_exc() -> str:
    return exception_text(current_exception()) + "\n"


def print_exception(exc: Any, value: Any = None, tb: Any = None, file: Any = None) -> None:
    text = "".join(format_exception(exc, value, tb))
    if file is None:
        sys.stderr.write(text)
    else:
        file.write(text)


def print_exc(file: Any = None) -> None:
    if file is None:
        sys.stderr.write(format_exc())
    else:
        file.write(format_exc())
