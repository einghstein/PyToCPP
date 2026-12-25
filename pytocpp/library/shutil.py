"""shutil: copying, moving and deleting files and folders.

Not here: archives, ignore_patterns(), chown(), disk_usage() and onerror/onexc.  Links are
followed when files are copied (follow_symlinks=True).
"""
from __future__ import annotations

import os
from typing import Any, Callable, NamedTuple, Optional

from _files import can_run, copy_mode, copy_times, remove_tree, screen_size

COPY_BUFSIZE = 256 * 1024


class Error(OSError):
    pass


class SameFileError(Error):
    """Source and destination are the same file."""


class SpecialFileError(OSError):
    pass


def _shown(path: Any) -> str:
    return repr(os.fspath(path)) if isinstance(path, str) else repr(path)


def _same(src: str, dst: str) -> bool:
    return os.path.exists(src) and os.path.exists(dst) and os.path.samefile(src, dst)


def copyfileobj(fsrc: Any, fdst: Any, length: int = 0) -> None:
    size = length or COPY_BUFSIZE
    while True:
        part = fsrc.read(size)
        if not part:
            return
        fdst.write(part)


def copyfile(src: Any, dst: Any) -> Any:
    source, target = os.fspath(src), os.fspath(dst)
    if _same(source, target):
        raise SameFileError(f"{_shown(src)} and {_shown(dst)} are the same file")
    with open(source, "rb") as fsrc:
        try:
            with open(target, "wb") as fdst:
                while part := fsrc.read(COPY_BUFSIZE):
                    fdst.write(part)
        except IsADirectoryError:
            if not os.path.exists(target):
                raise FileNotFoundError(f"Directory does not exist: {target}") from None
            raise
    return dst


def copymode(src: Any, dst: Any) -> None:
    copy_mode(os.fspath(src), os.fspath(dst))


def copystat(src: Any, dst: Any) -> None:
    copy_times(os.fspath(src), os.fspath(dst))
    copy_mode(os.fspath(src), os.fspath(dst))


def _inside(src: Any, dst: Any) -> Any:
    """Where a copy of `src` goes: into `dst` if that is a folder."""
    folder = os.fspath(dst)
    return os.path.join(folder, os.path.basename(os.fspath(src))) if os.path.isdir(folder) else dst


def copy(src: Any, dst: Any) -> Any:
    target = _inside(src, dst)
    copyfile(src, target)
    copymode(src, target)
    return target


def copy2(src: Any, dst: Any) -> Any:
    target = _inside(src, dst)
    copyfile(src, target)
    copystat(src, target)
    return target


def copytree(src: Any, dst: Any, symlinks: bool = False,
             ignore: Optional[Callable[[str, list[str]], Any]] = None,
             copy_function: Optional[Callable[[str, str], Any]] = None, dirs_exist_ok: bool = False) -> Any:
    if symlinks:
        raise NotImplementedError("copytree(symlinks=True) is not supported in C++")
    source, target = os.fspath(src), os.fspath(dst)
    names = os.listdir(source)
    skipped: set[str] = set() if ignore is None else {str(name) for name in ignore(source, names)}
    os.makedirs(target, exist_ok=dirs_exist_ok)
    problems: list[tuple[str, str, str]] = []
    for name in names:
        if name in skipped:
            continue
        here, there = os.path.join(source, name), os.path.join(target, name)
        try:
            if os.path.isdir(here):
                copytree(here, there, False, ignore, copy_function, dirs_exist_ok)
            elif copy_function is None:
                copy2(here, there)
            else:
                copy_function(here, there)
        except Error as e:
            problems.extend(e.args[0])
        except OSError as e:
            problems.append((here, there, str(e)))
    copystat(source, target)
    if problems:
        raise Error(problems)
    return dst


def rmtree(path: Any, ignore_errors: bool = False) -> None:
    name = os.fspath(path)
    try:
        remove_tree(name, ignore_errors)
    except OSError as e:
        if e.filename == name:
            e.filename = path                                # as it was given: maybe a Path
        raise


def move(src: Any, dst: Any) -> Any:
    source, folder = os.fspath(src), os.fspath(dst)
    target = dst
    if os.path.isdir(folder):
        if _same(source, folder) and not os.path.islink(source):
            os.rename(source, folder)
            return None
        target = os.path.join(folder, os.path.basename(source.rstrip("/")))
        if os.path.exists(target):
            raise Error(f"Destination path '{target}' already exists")
    try:
        os.rename(source, os.fspath(target))
    except OSError:
        if os.path.islink(source):
            raise
        if os.path.isdir(source):
            inner, outer = os.path.abspath(folder) + "/", os.path.abspath(source) + "/"
            if inner.startswith(outer):
                raise Error(f"Cannot move a directory '{source}' into itself '{folder}'.") from None
            copytree(source, target)
            rmtree(source)
        else:
            copy2(source, target)
            os.unlink(source)
    return target


def which(cmd: Any, path: Optional[str] = None) -> Optional[str]:
    name = os.fspath(cmd)
    if os.path.dirname(name):
        return name if os.path.isfile(name) and can_run(name) else None
    places = os.environ.get("PATH", "/bin:/usr/bin") if path is None else path
    seen: set[str] = set()
    for folder in places.split(":"):
        if folder in seen:
            continue
        seen.add(folder)
        found = os.path.join(folder, name)
        if os.path.isfile(found) and can_run(found):
            return found
    return None


class terminal_size(NamedTuple):
    columns: int
    lines: int

    def __repr__(self) -> str:
        return f"os.terminal_size(columns={self.columns}, lines={self.lines})"


def get_terminal_size(fallback: tuple[int, int] = (80, 24)) -> terminal_size:
    columns, lines = screen_size(fallback[0], fallback[1])
    return terminal_size(columns, lines)
