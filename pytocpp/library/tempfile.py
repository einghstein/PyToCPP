"""tempfile: files and folders that go away by themselves.

Not here: mkstemp() (the translator has no numbers of open files) and SpooledTemporaryFile.
"""
from __future__ import annotations

import os
import random
from typing import Any, Iterator, Optional

from _files import Cleaner, can_write, make_private_dir, make_private_file, remove_tree

TMP_MAX = 10000
tempdir: Optional[str] = None
_names = random.Random()


def gettempprefix() -> str:
    return "tmp"


def gettempdir() -> str:
    global tempdir
    if tempdir is None:
        places = [os.environ.get(name, "") for name in ("TMPDIR", "TEMP", "TMP")] + ["/tmp", "/var/tmp", "/usr/tmp"]
        for place in [p for p in places if p] + [os.getcwd()]:
            if os.path.isdir(place) and can_write(place):
                tempdir = os.path.abspath(place)
                break
        else:
            raise FileNotFoundError("No usable temporary directory found")
    return str(tempdir)


def _candidate(suffix: Optional[str], prefix: Optional[str], dir: Any) -> str:
    name = "".join(_names.choices("abcdefghijklmnopqrstuvwxyz0123456789_", k=8))
    folder = gettempdir() if dir is None else os.path.abspath(os.fspath(dir))
    return os.path.join(folder, f"{'tmp' if prefix is None else prefix}{name}{suffix or ''}")


def mkdtemp(suffix: Optional[str] = None, prefix: Optional[str] = None, dir: Any = None) -> str:
    for _ in range(TMP_MAX):
        path = _candidate(suffix, prefix, dir)
        try:
            make_private_dir(path)
        except FileExistsError:
            continue
        return path
    raise FileExistsError("No usable temporary directory name found")


def _new_file(suffix: Optional[str], prefix: Optional[str], dir: Any) -> str:
    for _ in range(TMP_MAX):
        path = _candidate(suffix, prefix, dir)
        try:
            make_private_file(path)
        except FileExistsError:
            continue
        return path
    raise FileExistsError("No usable temporary file name found")


class TemporaryDirectory:
    """A folder that is deleted at the end of a `with` block, by cleanup(), or with this object."""

    def __init__(self, suffix: Optional[str] = None, prefix: Optional[str] = None, dir: Any = None,
                 ignore_cleanup_errors: bool = False, *, delete: bool = True):
        self.name = mkdtemp(suffix, prefix, dir)
        self._ignore_errors = ignore_cleanup_errors
        self._delete = delete
        self._cleaner = Cleaner(self.name)
        if not delete:
            self._cleaner.detach()

    def __repr__(self) -> str:
        return f"<TemporaryDirectory {self.name!r}>"

    def __enter__(self) -> str:
        return self.name

    def __exit__(self, exc: Any, value: Any, tb: Any) -> None:
        if self._delete:
            self.cleanup()

    def cleanup(self) -> None:
        self._cleaner.detach()
        if os.path.exists(self.name):
            remove_tree(self.name, self._ignore_errors)


class _TemporaryFileWrapper:
    """An open file with a name.  Closing it deletes it, unless delete=False."""

    def __init__(self, file: Any, name: str, delete: bool, delete_on_close: bool):
        self.file = file
        self.name = name
        self.mode: str = file.mode
        self.delete = delete
        self._on_close = delete and delete_on_close
        self._cleaner = Cleaner(name)
        if not delete:
            self._cleaner.detach()

    def __enter__(self) -> _TemporaryFileWrapper:
        self.file.__enter__()
        return self

    def __exit__(self, exc: Any, value: Any, tb: Any) -> None:
        self.file.close()
        self._remove()

    def _remove(self) -> None:
        if self.delete and self._cleaner.detach() and os.path.exists(self.name):
            os.unlink(self.name)

    def close(self) -> None:
        self.file.close()
        if self._on_close:
            self._remove()

    @property
    def closed(self) -> bool:
        return bool(self.file.closed)

    def __iter__(self) -> Iterator[Any]:
        for line in self.file:
            yield line

    def read(self, size: int = -1) -> Any:
        return self.file.read(size)

    def readline(self, size: int = -1) -> Any:
        return self.file.readline(size)

    def readlines(self) -> Any:
        return self.file.readlines()

    def write(self, data: Any) -> int:
        return int(self.file.write(data))

    def writelines(self, lines: Any) -> None:
        self.file.writelines(lines)

    def flush(self) -> None:
        self.file.flush()

    def seek(self, offset: int, whence: int = 0) -> int:
        return int(self.file.seek(offset, whence))

    def tell(self) -> int:
        return int(self.file.tell())

    def truncate(self, size: Any = None) -> int:
        return int(self.file.truncate(size))

    def fileno(self) -> int:
        return int(self.file.fileno())


def NamedTemporaryFile(mode: str = "w+b", buffering: int = -1, encoding: Optional[str] = None,
                       newline: Optional[str] = None, suffix: Optional[str] = None,
                       prefix: Optional[str] = None, dir: Any = None, delete: bool = True, *,
                       errors: Optional[str] = None, delete_on_close: bool = True) -> _TemporaryFileWrapper:
    path = _new_file(suffix, prefix, dir)
    try:
        file: Any = open(path, mode, buffering, encoding, errors, newline)
    except Exception:
        os.unlink(path)
        raise
    return _TemporaryFileWrapper(file, path, delete, delete_on_close)


def TemporaryFile(mode: str = "w+b", buffering: int = -1, encoding: Optional[str] = None,
                  newline: Optional[str] = None, suffix: Optional[str] = None, prefix: Optional[str] = None,
                  dir: Any = None, *, errors: Optional[str] = None) -> Any:
    path = _new_file(suffix, prefix, dir)
    try:
        return open(path, mode, buffering, encoding, errors, newline)
    finally:
        os.unlink(path)
