"""shlex: words as a Unix shell reads them.  Not here: the class shlex()."""
from __future__ import annotations

from typing import Iterable

_SAFE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_@%+=:,./-"


def quote(s: str) -> str:
    if not s:
        return "''"
    if all(c in _SAFE for c in s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


def join(split_command: Iterable[str]) -> str:
    return " ".join(quote(word) for word in split_command)


def split(s: str, comments: bool = False, posix: bool = True) -> list[str]:
    words: list[str] = []
    word: list[str] = []
    state = " "                                               # between words, `a` in one, or a quote or backslash
    before = "a"                                              # the state a backslash interrupted
    quoted = False                                            # "" is a word, too
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        i += 1
        ended = False
        if state == "\\":
            if before != "a" and c != "\\" and c != before:
                word.append("\\")
            word.append(c)
            state = before
        elif state in "'\"":
            quoted = True
            if c == state:
                state = "a"
                if not posix:                                 # the word ends with its quotes
                    word.append(c)
                    state, ended = " ", True
            elif posix and c == "\\" and state == '"':
                before, state = state, c
            else:
                word.append(c)
        elif c in " \t\r\n":
            state, ended = " ", True
        elif comments and c == "#":
            while i < n and s[i] != "\n":
                i += 1
            i += 1
            if posix:
                ended = state == "a"
                state = " "
        elif posix and c == "\\":
            before, state = "a", c
        elif c in "'\"" and (posix or state == " "):
            state = c
            if not posix:
                word.append(c)
        else:
            word.append(c)
            state = "a"
        if ended:
            if word or posix and quoted:
                words.append("".join(word))
                word = []
            quoted = False
    if state == "\\":
        raise ValueError("No escaped character")
    if state in "'\"":
        raise ValueError("No closing quotation")
    if word or posix and quoted:
        words.append("".join(word))
    return words
