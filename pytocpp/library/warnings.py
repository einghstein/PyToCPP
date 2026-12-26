"""warnings: messages go to stderr as "Category: message".  Python also names the file and line."""
import sys
from typing import Any

_filters: list[tuple[str, str]] = []             # (action, name of the category), newest first
_seen: set[tuple[str, str]] = set()


def _is_a(error: Any, name: str) -> bool:
    if name == "Warning":
        return True
    if name == "DeprecationWarning":
        return isinstance(error, DeprecationWarning)
    if name == "UserWarning":
        return isinstance(error, UserWarning)
    if name == "RuntimeWarning":
        return isinstance(error, RuntimeWarning)
    if name == "FutureWarning":
        return isinstance(error, FutureWarning)
    return isinstance(error, SyntaxWarning)


def warn(message: Any, category: Any = None, stacklevel: int = 1, source: Any = None) -> None:
    error: Any = message
    if not isinstance(message, Warning):
        error = UserWarning(message) if category is None else category(message)
    action = "ignore" if isinstance(error, DeprecationWarning) else "default"
    for a, name in _filters:
        if _is_a(error, name):
            action = a
            break
    if action == "error":
        raise error
    if action == "ignore":
        return
    key = (type(error).__name__, str(error))
    if action != "always":
        if key in _seen:
            return
        _seen.add(key)
    print(f"{key[0]}: {key[1]}", file=sys.stderr)


def simplefilter(action: str, category: Any = Warning, lineno: int = 0, append: bool = False) -> None:
    name = category.__name__
    if name not in ("Warning", "DeprecationWarning", "UserWarning", "RuntimeWarning", "FutureWarning", "SyntaxWarning"):
        raise NotImplementedError("filters for warning classes of your own are not supported")
    _filters.insert(len(_filters) if append else 0, (action, name))


def resetwarnings() -> None:
    _filters.clear()


class catch_warnings:
    def __init__(self) -> None:
        self._saved: list[tuple[str, str]] = []

    def __enter__(self) -> None:
        self._saved = _filters[:]

    def __exit__(self, *exc: Any) -> None:
        _filters[:] = self._saved
