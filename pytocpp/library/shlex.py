"""shlex: words as a Unix shell reads them.  The class shlex has no `source` files and no `punctuation_chars`."""
from __future__ import annotations

import sys
from typing import Any, Iterable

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


class shlex:
    """Splits a text into tokens.  Its attributes can be changed before reading."""

    def __init__(self, instream: Any = None, infile: Any = None, posix: bool = False,
                 punctuation_chars: Any = False) -> None:
        if punctuation_chars:
            raise NotImplementedError("shlex with punctuation_chars is not supported by PyToCPP")
        if instream is None:
            instream = sys.stdin
        self._text: str = instream if isinstance(instream, str) else instream.read()
        self._at = 0
        self.infile = infile
        self.posix = posix
        self.eof: Any = None if posix else ""
        self.commenters = "#"
        self.wordchars = "abcdfeghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
        if posix:
            self.wordchars += "ßàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞ"
        self.whitespace = " \t\r\n"
        self.whitespace_split = False
        self.quotes = "'\""
        self.escape = "\\"
        self.escapedquotes = '"'
        self.lineno = 1
        self.token = ""
        self._state = " "                                     # "" at the end, "a" in a word, or a quote or escape
        self._pushed: list[Any] = []

    def push_token(self, tok: Any) -> None:
        self._pushed.insert(0, tok)

    def get_token(self) -> Any:
        if self._pushed:
            return self._pushed.pop(0)
        return self.read_token()

    def _next(self) -> str:
        if self._at >= len(self._text):
            return ""
        self._at += 1
        c = self._text[self._at - 1]
        if c == "\n":
            self.lineno += 1
        return c

    def _skip_line(self) -> None:
        while self._at < len(self._text) and self._text[self._at] != "\n":
            self._at += 1
        self._at += 1
        self.lineno += 1

    def read_token(self) -> Any:
        quoted = False
        before = " "                                          # the state an escape interrupted
        while True:
            c = self._next()
            state = self._state
            if state == "":
                self.token = ""
                break
            elif state == " ":
                if not c:
                    self._state = ""
                    break
                elif c in self.whitespace:
                    if self.token or self.posix and quoted:
                        break
                elif c in self.commenters:
                    self._skip_line()
                elif self.posix and c in self.escape:
                    before = "a"
                    self._state = c
                elif c in self.wordchars:
                    self.token = c
                    self._state = "a"
                elif c in self.quotes:
                    if not self.posix:
                        self.token = c
                    self._state = c
                elif self.whitespace_split:
                    self.token = c
                    self._state = "a"
                else:
                    self.token = c
                    break
            elif state in self.quotes:
                quoted = True
                if not c:
                    raise ValueError("No closing quotation")
                if c == state:
                    if not self.posix:
                        self.token += c
                        self._state = " "
                        break
                    self._state = "a"
                elif self.posix and c in self.escape and state in self.escapedquotes:
                    before = state
                    self._state = c
                else:
                    self.token += c
            elif state in self.escape:
                if not c:
                    raise ValueError("No escaped character")
                if before in self.quotes and c != state and c != before:
                    self.token += state
                self.token += c
                self._state = before
            else:
                if not c:
                    self._state = ""
                    break
                elif c in self.whitespace:
                    self._state = " "
                    if self.token or self.posix and quoted:
                        break
                elif c in self.commenters:
                    self._skip_line()
                    if self.posix:
                        self._state = " "
                        if self.token or quoted:
                            break
                elif self.posix and c in self.quotes:
                    self._state = c
                elif self.posix and c in self.escape:
                    before = "a"
                    self._state = c
                elif c in self.wordchars or c in self.quotes or self.whitespace_split:
                    self.token += c
                else:
                    self._pushed.append(c)
                    self._state = " "
                    if self.token or self.posix and quoted:
                        break
        result: Any = self.token
        self.token = ""
        if self.posix and not quoted and result == "":
            result = None
        return result

    def __iter__(self) -> "shlex":
        return self

    def __next__(self) -> Any:
        token = self.get_token()
        if token == self.eof:
            raise StopIteration
        return token
