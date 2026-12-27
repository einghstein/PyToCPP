"""glob: the files that match a pattern such as src/**/*.py.

Not here: dir_fd, translate(), and patterns in bytes.
"""
from __future__ import annotations

import os
from fnmatch import fnmatchcase
from typing import Any, Iterator, Optional


def has_magic(s: str) -> bool:
    return any(c in "*?[" for c in s)


def escape(pathname: str) -> str:
    return "".join(f"[{c}]" if c in "*?[" else c for c in pathname)


def glob(pathname: Any, *, root_dir: Any = None, recursive: bool = False, include_hidden: bool = False) -> list[str]:
    return list(iglob(pathname, root_dir=root_dir, recursive=recursive, include_hidden=include_hidden))


def iglob(pathname: Any, *, root_dir: Any = None, recursive: bool = False, include_hidden: bool = False) -> Iterator[str]:
    pattern = os.fspath(pathname)
    root = "" if root_dir is None else os.fspath(root_dir)
    found = _search(pattern, root, recursive, False, include_hidden)
    if not pattern or recursive and pattern.startswith("**"):
        first = next(found, "")                               # the empty name `**` starts with
        if first:
            return _with(first, found)
    return found


def _with(first: str, rest: Iterator[str]) -> Iterator[str]:
    yield first
    yield from rest


def _search(pattern: str, root: str, recursive: bool, only_folders: bool, hidden: bool) -> Iterator[str]:
    folder, base = os.path.split(pattern)
    if not has_magic(pattern):
        if base:
            if os.path.lexists(os.path.join(root, pattern)):
                yield pattern
        elif os.path.isdir(os.path.join(root, folder)):       # it ends with a slash
            yield pattern
        return
    if not folder:
        if recursive and base == "**":
            yield from _below(root, folder, only_folders, hidden)
        else:
            yield from _inside(root, folder, base, only_folders, hidden)
        return
    folders: list[str] | Iterator[str]
    if folder != pattern and has_magic(folder):
        folders = _search(folder, root, recursive, True, hidden)
    else:
        folders = [folder]
    for where in folders:
        place = os.path.join(root, where)
        if not has_magic(base):
            names = _exact(place, base)
        elif recursive and base == "**":
            names = _below(place, "", only_folders, hidden)
        else:
            names = _inside(place, "", base, only_folders, hidden)
        for name in names:
            yield os.path.join(where, name)


def _exact(folder: str, base: str) -> Iterator[str]:
    if base:
        if os.path.lexists(os.path.join(folder, base)):
            yield base
    elif os.path.isdir(folder):
        yield base


def _names(folder: str, only_folders: bool) -> list[str]:
    try:
        names = os.listdir(folder or ".")
    except OSError:
        return []
    if only_folders:
        names = [n for n in names if os.path.isdir(os.path.join(folder, n))]
    return names


def _inside(root: str, folder: str, pattern: str, only_folders: bool, hidden: bool) -> Iterator[str]:
    show = hidden or pattern.startswith(".")
    for name in _names(os.path.join(root, folder), only_folders):
        if (show or not name.startswith(".")) and fnmatchcase(name, pattern):
            yield name


def _below(root: str, folder: str, only_folders: bool, hidden: bool) -> Iterator[str]:
    """What `**` stands for: nothing, and everything below the folder."""
    place = os.path.join(root, folder)
    if not place or os.path.isdir(place):
        yield ""
    yield from _deeper(place, only_folders, hidden)


def _deeper(folder: str, only_folders: bool, hidden: bool) -> Iterator[str]:
    for name in _names(folder, only_folders):
        if hidden or not name.startswith("."):
            yield name
            for inner in _deeper(os.path.join(folder, name) if folder else name, only_folders, hidden):
                yield os.path.join(name, inner)
