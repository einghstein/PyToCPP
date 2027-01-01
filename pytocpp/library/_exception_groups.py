"""ExceptionGroup and what `except*` needs; pytocpp/async_code.py imports it where a module uses them."""
from __future__ import annotations

from typing import Any, Optional


class BaseExceptionGroup(BaseException):
    def __init__(self, message: str, exceptions: Any) -> None:
        super().__init__(message, exceptions)
        self.message = message
        self.exceptions = tuple(exceptions)
        if not self.exceptions:
            raise ValueError("second argument (exceptions) must be a non-empty sequence")

    def __str__(self) -> str:
        n = len(self.exceptions)
        return f"{self.message} ({n} sub-exception{'' if n == 1 else 's'})"


class ExceptionGroup(Exception):
    def __init__(self, message: str, exceptions: Any) -> None:
        super().__init__(message, exceptions)
        self.message = message
        self.exceptions = tuple(exceptions)
        if not self.exceptions:
            raise ValueError("second argument (exceptions) must be a non-empty sequence")

    def __str__(self) -> str:
        n = len(self.exceptions)
        return f"{self.message} ({n} sub-exception{'' if n == 1 else 's'})"

    def derive(self, exceptions: Any) -> ExceptionGroup:
        return ExceptionGroup(self.message, exceptions)

    def split(self, condition: Any) -> tuple[Optional[ExceptionGroup], Optional[ExceptionGroup]]:
        return split_group(self, condition)

    def subgroup(self, condition: Any) -> Optional[ExceptionGroup]:
        return split_group(self, condition)[0]


def split_group(group: ExceptionGroup, test: Any) -> tuple[Optional[ExceptionGroup], Optional[ExceptionGroup]]:
    """The part of the group that passes the test, and the rest."""
    if test(group):
        return group, None
    yes: list[Any] = []
    no: list[Any] = []
    for e in group.exceptions:
        if isinstance(e, ExceptionGroup):
            a, b = split_group(e, test)
            if a is not None:
                yes.append(a)
            if b is not None:
                no.append(b)
        elif test(e):
            yes.append(e)
        else:
            no.append(e)
    return (group.derive(yes) if yes else None), (group.derive(no) if no else None)


class StarHandlers:
    """The state of one `try ... except*`."""

    def __init__(self, error: Any) -> None:
        self.error = error
        self.plain = not isinstance(error, ExceptionGroup)
        self.rest: Any = error
        self.raised: list[Any] = []

    def match(self, test: Any) -> Any:
        rest = self.rest
        if rest is None:
            return None
        if not isinstance(rest, ExceptionGroup):
            if not test(rest):
                return None
            self.rest = None
            return ExceptionGroup("", [rest])
        found, self.rest = split_group(rest, test)
        return found

    def what_to_raise(self) -> Any:
        """None, or what is left after the handlers."""
        if not self.raised:
            return self.rest
        if self.rest is None and len(self.raised) == 1 and isinstance(self.raised[0], ExceptionGroup):
            return ExceptionGroup("", self.raised)
        return ExceptionGroup("", self.raised + ([] if self.rest is None else [self.rest]))
