"""Python comments and docstrings, carried over into the generated C++."""
from __future__ import annotations

import ast
import io
import re
import tokenize
from typing import Optional

_NOISE = re.compile(r"#\s*(type:|noqa|pylint|pragma|mypy|fmt:|isort|ruff|-\*-|!)|#!")


def _clean(text: str) -> str:
    text = text.lstrip("#").rstrip()
    if text.endswith("\\"):             # would continue the comment on the next line
        text += " ."
    return f"//{text}" if text.startswith((" ", "/")) or not text else f"// {text}"


class Comments:
    """Comments of one module by line; each is handed out once."""

    def __init__(self, source: str) -> None:
        self.own: dict[int, tuple[int, str]] = {}    # line -> (column, text)
        self.trailing: dict[int, str] = {}
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        except (tokenize.TokenError, SyntaxError):
            return
        for token in tokens:
            if token.type != tokenize.COMMENT or _NOISE.match(token.string):
                continue
            row, col = token.start
            if token.line[:col].strip():
                self.trailing[row] = _clean(token.string)
            else:
                self.own[row] = (col, _clean(token.string))

    def before(self, first: int, last: int) -> list[str]:
        """Own-line comments on lines first..last."""
        rows = sorted(r for r in self.own if first <= r <= last)
        return [self.own.pop(r)[1] for r in rows]

    def after(self, line: int, column: int) -> list[str]:
        """Comments that close a block: directly below ``line``, not dedented."""
        rows = []
        for row in sorted(r for r in self.own if r > line):
            if row != line + 1 or self.own[row][0] < column:
                break
            rows.append(row)
            line = row
        return [self.own.pop(r)[1] for r in rows]

    def on(self, first: int, last: int) -> Optional[str]:
        """Trailing comments on lines first..last, joined."""
        rows = [r for r in range(first, last + 1) if r in self.trailing]
        found = [self.trailing.pop(r) for r in rows]
        return " ".join([found[0], *(f[2:].strip() for f in found[1:])]) if found else None


def docstring_lines(node: ast.AST) -> list[str]:
    """The docstring of a module, class or function as comment lines."""
    text = ast.get_docstring(node, clean=True)
    if not text:
        return []
    return [_clean("# " + line) if line else "//" for line in text.strip().split("\n")]


def without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        return body[1:]
    return body
