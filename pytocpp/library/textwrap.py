"""textwrap: wrap, fill, shorten, dedent, indent and TextWrapper.

Written after the documented behaviour.  Text breaks at blanks, after hyphens inside
words and around dashes.
"""
from __future__ import annotations

import re

_BLANK = "\t\n\x0b\x0c\r "
_CHUNK = re.compile(
    r"[\t\n\x0b\x0c\r ]+"                                   # blanks
    r"|(?<=[\w!\"'&.,?])-{2,}(?=\w)"                        # a dash between words
    r"|[^\t\n\x0b\x0c\r ]+?(?:"                             # a word, up to
    r"-(?:(?<=[^\d\W]{2}-)|(?<=[^\d\W]-[^\d\W]-))(?=[^\d\W]-?[^\d\W])"   # its hyphen,
    r"|(?=[\t\n\x0b\x0c\r ]|\Z)"                            # its end
    r"|(?<=[\w!\"'&.,?])(?=-{2,}\w))")                      # or a dash
_WORD_OR_BLANKS = re.compile(r"[\t\n\x0b\x0c\r ]+|[^\t\n\x0b\x0c\r ]+")
_SENTENCE_END = re.compile(r"[a-z][\.\!\?][\"\']?\Z")


class TextWrapper:
    def __init__(self, width: int = 70, initial_indent: str = "", subsequent_indent: str = "",
                 expand_tabs: bool = True, replace_whitespace: bool = True,
                 fix_sentence_endings: bool = False, break_long_words: bool = True,
                 drop_whitespace: bool = True, break_on_hyphens: bool = True, tabsize: int = 8,
                 *, max_lines: int | None = None, placeholder: str = " [...]"):
        self.width = width
        self.initial_indent = initial_indent
        self.subsequent_indent = subsequent_indent
        self.expand_tabs = expand_tabs
        self.replace_whitespace = replace_whitespace
        self.fix_sentence_endings = fix_sentence_endings
        self.break_long_words = break_long_words
        self.drop_whitespace = drop_whitespace
        self.break_on_hyphens = break_on_hyphens
        self.tabsize = tabsize
        self.max_lines = max_lines
        self.placeholder = placeholder

    def _chunks(self, text: str) -> list[str]:
        if self.expand_tabs:
            text = text.expandtabs(self.tabsize)
        if self.replace_whitespace:
            text = "".join([" " if c in _BLANK else c for c in text])
        pattern = _CHUNK if self.break_on_hyphens else _WORD_OR_BLANKS
        chunks: list[str] = pattern.findall(text)
        if self.fix_sentence_endings:
            for i in range(len(chunks) - 1):
                if chunks[i + 1] == " " and _SENTENCE_END.search(chunks[i]):
                    chunks[i + 1] = "  "
        return chunks

    def _split_long(self, word: str, room: int) -> int:
        """How much of a word that is too long goes on this line."""
        end = room
        if self.break_on_hyphens and len(word) > room:
            hyphen = word.rfind("-", 0, room)
            if hyphen > 0 and any([c != "-" for c in word[:hyphen]]):
                end = hyphen + 1
        return end

    def wrap(self, text: str) -> list[str]:
        if self.width <= 0:
            raise ValueError(f"invalid width {self.width!r} (must be > 0)")
        if self.max_lines is not None:
            indent = self.subsequent_indent if self.max_lines > 1 else self.initial_indent
            if len(indent) + len(self.placeholder.lstrip()) > self.width:
                raise ValueError("placeholder too large for max width")
        chunks = self._chunks(text)
        chunks.reverse()
        lines: list[str] = []
        while chunks:
            indent = self.subsequent_indent if lines else self.initial_indent
            width = self.width - len(indent)
            if self.drop_whitespace and lines and chunks[-1].strip() == "":
                chunks.pop()
            line: list[str] = []
            length = 0
            while chunks and length + len(chunks[-1]) <= width:
                length += len(chunks[-1])
                line.append(chunks.pop())
            if chunks and len(chunks[-1]) > width:
                room = 1 if width < 1 else width - length
                word = chunks.pop()
                if self.break_long_words:
                    end = self._split_long(word, room)
                    line.append(word[:end])
                    chunks.append(word[end:])
                elif line:
                    chunks.append(word)
                else:
                    line.append(word)
                length = sum([len(c) for c in line])
            if self.drop_whitespace and line and line[-1].strip() == "":
                length -= len(line.pop())
            if not line:
                continue
            last = self.max_lines is not None and len(lines) + 1 >= self.max_lines
            rest = bool(chunks) and not (self.drop_whitespace and len(chunks) == 1
                                         and not chunks[0].strip())
            if not last or not rest and length <= width:
                lines.append(indent + "".join(line))
                continue
            while line:
                if line[-1].strip() and length + len(self.placeholder) <= width:
                    line.append(self.placeholder)
                    lines.append(indent + "".join(line))
                    break
                length -= len(line.pop())
            else:
                if lines:
                    before = lines[-1].rstrip()
                    if len(before) + len(self.placeholder) <= self.width:
                        lines[-1] = before + self.placeholder
                        break
                lines.append(indent + self.placeholder.lstrip())
            break
        return lines

    def fill(self, text: str) -> str:
        return "\n".join(self.wrap(text))


def wrap(text: str, width: int = 70, *, initial_indent: str = "", subsequent_indent: str = "",
         expand_tabs: bool = True, replace_whitespace: bool = True,
         fix_sentence_endings: bool = False, break_long_words: bool = True,
         drop_whitespace: bool = True, break_on_hyphens: bool = True, tabsize: int = 8,
         max_lines: int | None = None, placeholder: str = " [...]") -> list[str]:
    wrapper = TextWrapper(width, initial_indent, subsequent_indent, expand_tabs,
                          replace_whitespace, fix_sentence_endings, break_long_words,
                          drop_whitespace, break_on_hyphens, tabsize, max_lines=max_lines,
                          placeholder=placeholder)
    return wrapper.wrap(text)


def fill(text: str, width: int = 70, *, initial_indent: str = "", subsequent_indent: str = "",
         expand_tabs: bool = True, replace_whitespace: bool = True,
         fix_sentence_endings: bool = False, break_long_words: bool = True,
         drop_whitespace: bool = True, break_on_hyphens: bool = True, tabsize: int = 8,
         max_lines: int | None = None, placeholder: str = " [...]") -> str:
    wrapper = TextWrapper(width, initial_indent, subsequent_indent, expand_tabs,
                          replace_whitespace, fix_sentence_endings, break_long_words,
                          drop_whitespace, break_on_hyphens, tabsize, max_lines=max_lines,
                          placeholder=placeholder)
    return wrapper.fill(text)


def shorten(text: str, width: int, *, initial_indent: str = "", subsequent_indent: str = "",
            fix_sentence_endings: bool = False, break_long_words: bool = True,
            break_on_hyphens: bool = True, placeholder: str = " [...]") -> str:
    wrapper = TextWrapper(width, initial_indent, subsequent_indent, True, True,
                          fix_sentence_endings, break_long_words, True, break_on_hyphens,
                          max_lines=1, placeholder=placeholder)
    return wrapper.fill(" ".join(text.strip().split()))


def dedent(text: str) -> str:
    lines = ["" if not line.strip(" \t") else line for line in text.split("\n")]
    indents = [line[:len(line) - len(line.lstrip(" \t"))] for line in lines if line]
    if not indents:
        return "\n".join(lines)
    shortest, longest = min(indents), max(indents)
    same = 0
    while same < len(shortest) and shortest[same] == longest[same]:
        same += 1
    return "\n".join([line[same:] for line in lines])


def indent(text: str, prefix: str, predicate=None) -> str:
    out: list[str] = []
    for line in text.splitlines(True):
        wanted = line.strip() != "" if predicate is None else predicate(line)
        out.append(prefix + line if wanted else line)
    return "".join(out)
