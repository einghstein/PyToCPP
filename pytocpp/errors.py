"""Errors reported to the person running the translator."""
from __future__ import annotations

import ast
from typing import Optional


class TranslateError(Exception):
    """Python we cannot translate faithfully.  Always names file and line."""

    def __init__(
        self,
        message: str,
        node: Optional[ast.AST] = None,
        path: Optional[str] = None,
        hint: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.path = path
        self.line = getattr(node, "lineno", None)
        self.col = getattr(node, "col_offset", None)
        self.hint = hint

    def render(self) -> str:
        where = self.path or "<unknown>"
        if self.line is not None:
            where += f":{self.line}"
            if self.col is not None:
                where += f":{self.col + 1}"
        text = f"{where}: error: {self.message}"
        if self.hint:
            text += f"\n  hint: {self.hint}"
        return text

    __str__ = render
