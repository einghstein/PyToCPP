"""fnmatch: file names against patterns such as *.txt.

Not here: translate(), whose result is a regular expression only Python's `re` understands.
"""
from __future__ import annotations

import os
from typing import Any, Iterable


class _Pattern:
    """A pattern taken apart: each piece matches one character; None stands for `*`."""

    def __init__(self, pattern: str) -> None:
        self.pieces: list[_Piece | None] = []
        i, n = 0, len(pattern)
        while i < n:
            c = pattern[i]
            i += 1
            if c == "*":
                if not self.pieces or self.pieces[-1] is not None:
                    self.pieces.append(None)
            elif c == "?":
                self.pieces.append(_Piece([], True))
            elif c == "[":
                end = i + 1 if pattern[i:i + 1] == "!" else i
                if pattern[end:end + 1] == "]":
                    end += 1
                end = pattern.find("]", end)
                if end < 0:
                    self.pieces.append(_Piece([("[", "[")], False))
                else:
                    self.pieces.append(_char_set(pattern[i:end]))
                    i = end + 1
            else:
                self.pieces.append(_Piece([(c, c)], False))

    def match(self, name: str) -> bool:
        pieces = self.pieces
        i = p = 0
        star = -1                                             # where the last `*` was, and what it took
        taken = 0
        while i < len(name):
            piece = pieces[p] if p < len(pieces) else _NOTHING
            if piece is None:
                star, taken = p, i
                p += 1
            elif piece.takes(name[i]):
                i += 1
                p += 1
            elif star >= 0:
                taken += 1
                i, p = taken, star + 1
            else:
                return False
        while p < len(pieces) and pieces[p] is None:
            p += 1
        return p == len(pieces)


class _Piece:
    def __init__(self, ranges: list[tuple[str, str]], negated: bool) -> None:
        self.ranges = ranges
        self.negated = negated

    def takes(self, c: str) -> bool:
        for low, high in self.ranges:
            if low <= c <= high:
                return not self.negated
        return self.negated


_NOTHING = _Piece([], False)


def _char_set(text: str) -> _Piece:
    """The inside of [...]: `a-z`, `!` in front for all others; ranges like `z-a` are empty."""
    chunks: list[str] = []                                    # what is between the hyphens of ranges
    start = 0
    k = text.find("-", 2 if text.startswith("!") else 1)
    while k >= 0:
        chunks.append(text[start:k])
        start = k + 1
        k = text.find("-", k + 3)
    if start < len(text):
        chunks.append(text[start:])
    else:
        chunks[-1] += "-"
    for i in range(len(chunks) - 1, 0, -1):
        if chunks[i - 1][-1] > chunks[i][0]:
            chunks[i - 1] = chunks[i - 1][:-1] + chunks[i][1:]
            del chunks[i]
    negated = chunks[0].startswith("!")                       # perhaps only now, as in CPython
    if negated:
        chunks[0] = chunks[0][1:]
    ranges: list[tuple[str, str]] = []
    if not chunks[0] and len(chunks) > 1:                     # a hyphen in front is just a hyphen
        ranges.append(("-", "-"))
        del chunks[0]
    for i, chunk in enumerate(chunks):
        first = 0
        if i > 0:
            ranges.append((chunks[i - 1][-1], chunk[0]))
            first = 1
        ranges += [(c, c) for c in (chunk[first:-1] if i < len(chunks) - 1 else chunk[first:])]
    return _Piece(ranges, negated)


_cache: dict[str, _Pattern] = {}


def _compiled(pattern: str) -> _Pattern:
    found = _cache.get(pattern)
    if found is None:
        if len(_cache) > 500:
            _cache.clear()
        found = _cache[pattern] = _Pattern(pattern)
    return found


def fnmatchcase(name: str, pat: str) -> bool:
    return _compiled(pat).match(name)


def fnmatch(name: Any, pat: Any) -> bool:
    return _compiled(os.fspath(pat)).match(os.fspath(name))


def filter(names: Iterable[str], pat: str) -> list[str]:
    pattern = _compiled(pat)
    return [name for name in names if pattern.match(name)]
