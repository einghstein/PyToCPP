"""Everything that can go wrong because of the user's files."""
from __future__ import annotations


class QuillError(Exception):
    """Base of all expected errors; the command line shows them without a traceback."""

    def __init__(self, message: str, *, path: str | None = None, line: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.path = path
        self.line = line

    def __str__(self) -> str:
        where = self.path or ""
        if self.line is not None:
            where += f":{self.line}"
        return f"{where}: {self.message}" if where else self.message


class ConfigError(QuillError):
    pass


class ContentError(QuillError):
    pass


class TemplateError(QuillError):
    pass


class TemplateSyntaxError(TemplateError):
    pass


class UndefinedError(TemplateError):
    def __init__(self, name: str, **where) -> None:
        super().__init__(f"'{name}' is undefined", **where)
        self.name = name
