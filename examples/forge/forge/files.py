"""Files of a project: patterns, fingerprints and what changed in them."""
from __future__ import annotations

import difflib
import glob
import hashlib
import os
import stat
from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class Print:
    """Enough of a file to see that it is a different one."""

    size: int
    modified: int
    digest: str

    def as_list(self) -> list[object]:
        return [self.size, self.modified, self.digest]


def expand(root: str, patterns: Iterable[str]) -> list[str]:
    """Files below `root`, relative to it; "!pattern" takes some away again."""
    found: set[str] = set()
    for pattern in patterns:
        negative = pattern.startswith("!")
        names = set(glob.glob(pattern.lstrip("!"), root_dir=root, recursive=True))
        if negative:
            found -= names
        else:
            found |= {n for n in names if not os.path.isdir(os.path.join(root, n))}
    return sorted(found)


def missing(root: str, names: Iterable[str]) -> list[str]:
    return [n for n in names if not glob.has_magic(n) and not os.path.exists(os.path.join(root, n))]


def fingerprint(path: str, before: Optional[Print] = None) -> Print:
    """The digest is only worked out again if the size or the time changed."""
    info = os.stat(path)
    if before is not None and (before.size, before.modified) == (info.st_size, info.st_mtime_ns):
        return before
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 16):
            sha.update(block)
    return Print(info.st_size, info.st_mtime_ns, sha.hexdigest()[:16])


def snapshot(root: str, names: Iterable[str]) -> dict[str, str]:
    """The text of the files that are there now, to compare with later."""
    texts: dict[str, str] = {}
    for name in names:
        path = os.path.join(root, name)
        if os.path.isfile(path) and os.stat(path).st_size < 1 << 20:
            with open(path, encoding="utf-8", errors="replace") as f:
                texts[name] = f.read()
    return texts


def changes(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """One unified diff for all files."""
    lines: list[str] = []
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name, ""), after.get(name, "")
        if old != new:
            lines.extend(difflib.unified_diff(
                old.splitlines(), new.splitlines(), f"old/{name}" if name in before else "/dev/null",
                f"new/{name}" if name in after else "/dev/null", n=1, lineterm=""))
    return lines


def describe(root: str, name: str) -> str:
    info = os.lstat(os.path.join(root, name))
    return f"{stat.filemode(info.st_mode)} {info.st_size:>7,} {name}"


def remove(root: str, names: Iterable[str]) -> list[str]:
    """Deletes files, and then folders that became empty."""
    gone = []
    folders: set[str] = set()
    for name in names:
        path = os.path.join(root, name)
        try:
            os.remove(path)
        except FileNotFoundError:
            continue
        gone.append(name)
        folders.add(os.path.dirname(name))
    for folder in sorted(folders, key=len, reverse=True):
        while folder:
            try:
                os.rmdir(os.path.join(root, folder))
            except OSError:                                   # not empty, or gone already
                break
            folder = os.path.dirname(folder)
    return gone
