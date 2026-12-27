"""Reading forge.ini."""
from __future__ import annotations

import configparser
import os
import platform
import shlex
from string import Template
from typing import Iterator, Mapping

from .clock import parse_duration
from .errors import ConfigError
from .model import Command, Task, Trait

FILE = "forge.ini"
_KNOWN = {"about", "needs", "inputs", "outputs", "run", "timeout", "every", "traits", "only on"}


class Project:
    """The tasks of one folder, in the order of the file."""

    def __init__(self, root: str, tasks: dict[str, Task], variables: dict[str, str]) -> None:
        self.root = root
        self.tasks = tasks
        self.variables = variables

    def __iter__(self) -> Iterator[Task]:
        return iter(self.tasks.values())

    def __len__(self) -> int:
        return len(self.tasks)

    def __getitem__(self, name: str) -> Task:
        return self.tasks[name]

    def path(self, *parts: str) -> str:
        return os.path.join(self.root, *parts)


def _parser() -> configparser.ConfigParser:
    return configparser.ConfigParser(
        interpolation=None, delimiters=("=",), comment_prefixes=("#",), inline_comment_prefixes=None,
        empty_lines_in_values=False, default_section="defaults")


def _fill(text: str, variables: Mapping[str, str], task: str) -> str:
    try:
        return Template(text).substitute(variables)
    except KeyError as e:
        raise ConfigError(f"unknown variable ${e.args[0]}", task=task) from None
    except ValueError as e:
        raise ConfigError(f"bad placeholder in {text!r} ({e})", task=task) from e


def _commands(text: str, variables: Mapping[str, str], task: str) -> list[Command]:
    commands = []
    for number, line in enumerate(filter(None, map(str.strip, text.splitlines())), start=1):
        if line.startswith("!"):
            commands.append(Command(number, ("sh", "-c", line[1:].strip()), shell=True))
            continue
        try:
            words = shlex.split(line, comments=True)
        except ValueError as e:
            raise ConfigError(f"command {number}: {e}", task=task) from e
        if words:
            commands.append(Command(number, tuple(_fill(w, variables, task) for w in words)))
    return commands


def _traits(text: str, task: str) -> Trait:
    traits = Trait.PLAIN
    for word in text.replace(",", " ").split():
        try:
            traits |= Trait[word.upper()]
        except KeyError:
            raise ConfigError(f"unknown trait {word!r}", task=task) from None
    return traits


def _task(name: str, section: configparser.SectionProxy, variables: Mapping[str, str]) -> Task:
    task = Task(name)
    for key in section:
        value = section[key]
        match key.split(".", 1):
            case ["env", variable]:
                task.env[variable.upper()] = _fill(value, variables, name)
            case ["about"]:
                task.description = value
            case ["needs"]:
                task.needs = value.split()
            case ["inputs" | "outputs" as which]:
                words = [_fill(w, variables, name) for w in shlex.split(value)]
                if which == "inputs":
                    task.inputs = words
                else:
                    task.outputs = words
            case ["run"]:
                task.commands = _commands(value, variables, name)
            case ["timeout" | "every" as which]:
                try:
                    seconds = parse_duration(value)
                except ValueError as e:
                    raise ConfigError(str(e), task=name) from e
                if which == "timeout":
                    task.timeout = seconds
                else:
                    task.every = int(seconds // 60)
            case ["traits"]:
                task.traits = _traits(value, name)
            case ["only on"]:
                pass
            case _:
                raise ConfigError(f"unknown setting {key!r}", task=name)
    return task


def load(root: str, extra: Mapping[str, str] | None = None) -> Project:
    parser = _parser()
    path = os.path.join(root, FILE)
    if not parser.read(path, encoding="utf-8"):
        raise ConfigError(f"there is no {FILE} in {os.path.basename(os.path.abspath(root))!r}")
    variables = {"system": platform.system().lower()}
    if parser.has_section("variables"):
        for key, value in parser.items("variables"):
            if key not in parser.defaults():
                variables[key] = _fill(value, variables, "variables")
    variables.update(extra or {})
    tasks: dict[str, Task] = {}
    for title in parser.sections():
        kind, _, name = title.partition(" ")
        if title == "variables":
            continue
        if kind != "task" or not name:
            raise ConfigError(f"unknown section [{title}]")
        section = parser[title]
        only = section.get("only on", "").lower().split()
        if only and platform.system().lower() not in only:
            continue
        tasks[name] = _task(name, section, variables)
    return Project(root, tasks, variables)


def known_settings() -> list[str]:
    return sorted(_KNOWN)
