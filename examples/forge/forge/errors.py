"""Everything that can go wrong and is not a bug."""
from __future__ import annotations

from typing import Iterable, Optional


class ForgeError(Exception):
    """Shown to the user without a traceback."""

    exit_code = 2


class ConfigError(ForgeError):
    def __init__(self, message: str, *, task: Optional[str] = None) -> None:
        super().__init__(f"[{task}] {message}" if task else message)
        self.task = task


class UnknownTask(ForgeError):
    def __init__(self, name: str, close: Iterable[str] = ()) -> None:
        hint = ", ".join(repr(c) for c in close)
        super().__init__(f"no task named {name!r}" + (f"; did you mean {hint}?" if hint else ""))
        self.name = name


class CycleFound(ForgeError):
    exit_code = 3

    def __init__(self, path: list[str]) -> None:
        super().__init__("tasks need each other: " + " -> ".join(path))
        self.path = path


class CommandFailed(ForgeError):
    """A command of a task did not work; the task fails, forge goes on."""

    exit_code = 1

    def __init__(self, command: str, reason: str, output: str = "") -> None:
        super().__init__(f"{command}: {reason}")
        self.command = command
        self.output = output
