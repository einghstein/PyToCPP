"""Tasks and what became of them."""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import NamedTuple, Optional


class Status(enum.Enum):
    WAITING = "waiting"
    DONE = "done"
    FRESH = "up to date"
    FAILED = "failed"
    SKIPPED = "skipped"

    @property
    def good(self) -> bool:
        return self in (Status.DONE, Status.FRESH)

    @property
    def mark(self) -> str:
        return {"done": "+", "up to date": "=", "failed": "!", "skipped": "-"}.get(self.value, "?")


class Trait(enum.Flag):
    PLAIN = 0
    ALWAYS = enum.auto()          # runs even when nothing changed
    HIDDEN = enum.auto()          # not shown by `list`
    TOLERANT = enum.auto()        # may fail without stopping others


@dataclass(frozen=True, order=True)
class Command:
    line: int
    words: tuple[str, ...]
    shell: bool = False

    @property
    def program(self) -> str:
        return self.words[0]

    @property
    def built_in(self) -> bool:
        return self.program.startswith("@")

    def __str__(self) -> str:
        return self.words[-1] if self.shell else " ".join(self.words)


@dataclass
class Task:
    name: str
    description: str = ""
    needs: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    commands: list[Command] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    traits: Trait = Trait.PLAIN
    timeout: Optional[float] = None
    every: int = 0                # minutes; 0: not repeated

    def __contains__(self, trait: Trait) -> bool:
        return bool(self.traits & trait)

    @property
    def group(self) -> str:
        return self.name.partition(".")[0]


class Reason(NamedTuple):
    """Why a task has to run."""

    kind: str
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.kind}: {self.detail}" if self.detail else self.kind


@dataclass
class Outcome:
    task: str
    status: Status = Status.WAITING
    seconds: float = 0.0
    output: str = ""
    error: str = ""
    reason: Optional[Reason] = None
    changed: list[str] = field(default_factory=list)

    def summary(self) -> str:
        text = f"{self.status.mark} {self.task:<16} {self.status.value}"
        if self.status is Status.DONE and self.reason:
            text += f" ({self.reason})"
        elif self.error:
            text += f": {self.error.splitlines()[0]}"
        return text
