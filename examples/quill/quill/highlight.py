"""Colours for code blocks: every language is a list of patterns, tried in order."""
from __future__ import annotations

import re
from functools import lru_cache
from html import escape
from typing import Iterator, NamedTuple


class Token(NamedTuple):
    kind: str
    text: str


_PYTHON_WORDS = """False None True and as assert async await break class continue def del elif else except finally
for from global if import in is lambda nonlocal not or pass raise return try while with yield match case"""
_PYTHON_BUILTINS = """abs all any bool bytes dict enumerate filter float int isinstance len list map max min
open print range repr reversed set sorted str sum super tuple type zip"""
_C_WORDS = """auto bool break case char class const continue default delete do double else enum false float for if
inline int long namespace new nullptr operator private public return short signed sizeof static struct switch
template this throw true typedef typename unsigned using virtual void while"""

LANGUAGES: dict[str, list[tuple[str, str]]] = {
    "python": [
        ("comment", r"#[^\n]*"),
        ("string", r"[rbfRBF]{0,2}(?:\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"),
        ("decorator", r"@[\w.]+"),
        ("number", r"\b(?:0[xX][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)\b"),
        ("keyword", r"\b(?:" + "|".join(_PYTHON_WORDS.split()) + r")\b"),
        ("builtin", r"\b(?:" + "|".join(_PYTHON_BUILTINS.split()) + r")\b(?=\()"),
        ("name", r"[A-Za-z_]\w*"),
        ("operator", r"[-+*/%=<>!&|^~:]+"),
    ],
    "cpp": [
        ("comment", r"//[^\n]*|/\*[\s\S]*?\*/"),
        ("preprocessor", r"(?m:^[ \t]*#[^\n]*)"),
        ("string", r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])+'"),
        ("number", r"\b(?:0[xX][\da-fA-F]+|\d+(?:\.\d+)?[fFuUlL]*)\b"),
        ("keyword", r"\b(?:" + "|".join(_C_WORDS.split()) + r")\b"),
        ("name", r"[A-Za-z_]\w*"),
        ("operator", r"[-+*/%=<>!&|^~:]+"),
    ],
    "json": [
        ("key", r"\"(?:\\.|[^\"\\])*\"(?=\s*:)"),
        ("string", r"\"(?:\\.|[^\"\\])*\""),
        ("number", r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?"),
        ("keyword", r"\b(?:true|false|null)\b"),
    ],
    "sh": [
        ("comment", r"(?:(?<=\s)|^)#[^\n]*"),
        ("string", r"\"(?:\\.|[^\"\\])*\"|'[^']*'"),
        ("variable", r"\$(?:\w+|\{[^}]*\})"),
        ("keyword", r"\b(?:if|then|else|fi|for|in|do|done|while|case|esac|function|export)\b"),
        ("option", r"(?<=\s)--?[A-Za-z][\w-]*"),
    ],
}
ALIASES = {"py": "python", "python3": "python", "c": "cpp", "c++": "cpp", "bash": "sh", "shell": "sh"}


@lru_cache(maxsize=None)
def _compiled(language: str) -> re.Pattern[str] | None:
    rules = LANGUAGES.get(ALIASES.get(language, language))
    if rules is None:
        return None
    return re.compile("|".join(f"(?P<{kind}>{pattern})" for kind, pattern in rules))


def tokenize(code: str, language: str) -> Iterator[Token]:
    pattern = _compiled(language)
    if pattern is None:
        yield Token("", code)
        return
    pos = 0
    for found in pattern.finditer(code):
        if found.start() > pos:
            yield Token("", code[pos:found.start()])
        yield Token(found.lastgroup or "", found.group())
        pos = found.end()
    if pos < len(code):
        yield Token("", code[pos:])


def highlight(code: str, language: str, marked: frozenset[int] = frozenset()) -> str:
    """The code as HTML; lines whose number is in ``marked`` get a <mark>."""
    parts: list[str] = []
    for kind, text in tokenize(code, language):
        if kind in ("", "name"):
            parts.append(escape(text, quote=False))
            continue
        # A token over several lines is closed at every line end, so that lines stay whole.
        pieces = [f'<span class="{kind[:3]}">{escape(piece, quote=False)}</span>' if piece else ""
                  for piece in text.split("\n")]
        parts.append("\n".join(pieces))
    html = "".join(parts)
    if not marked:
        return html
    return "\n".join(f"<mark>{line}</mark>" if number in marked else line
                     for number, line in enumerate(html.split("\n"), 1))
