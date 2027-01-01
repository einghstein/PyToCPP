"""atexit: functions to call when the program ends."""
from __future__ import annotations

from typing import Any

from _weakref import at_exit

_calls: list[Any] = []


def _run_exitfuncs() -> None:
    error: Any = None
    while _calls:
        func, args, kwargs = _calls.pop()
        try:
            func(*args, **kwargs)
        except BaseException as e:
            error = e
    if error is not None:
        raise error


def register(func: Any, *args: Any, **kwargs: Any) -> Any:
    at_exit(_run_exitfuncs)
    _calls.append((func, args, kwargs))
    return func


def unregister(func: Any) -> None:
    _calls[:] = [c for c in _calls if c[0] != func]


def _clear() -> None:
    _calls.clear()


def _ncallbacks() -> int:
    return len(_calls)
