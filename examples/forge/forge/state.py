"""What forge remembers between two runs: .forge/state.json and .forge/history.json"""
from __future__ import annotations

import errno
import json
import os
from contextlib import suppress
from typing import Any, Iterable, Optional

from .files import Print, expand, fingerprint, missing
from .model import Outcome, Reason, Status, Task, Trait

FOLDER = ".forge"


class State:
    def __init__(self, root: str) -> None:
        self.root = root
        self.folder = os.path.join(root, FOLDER)
        self._tasks: dict[str, Any] = self._read("state.json", {})
        self._prints: dict[str, Print] = {}

    def _read(self, name: str, default: Any) -> Any:
        try:
            with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                return json.load(f)
        except OSError as e:
            if e.errno != errno.ENOENT:
                raise
        except json.JSONDecodeError:
            pass                                              # damaged: as if there were none
        return default

    def _write(self, name: str, data: Any) -> None:
        with suppress(FileExistsError):
            os.mkdir(self.folder)
        path = os.path.join(self.folder, name)
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, sort_keys=True)
        os.replace(path + ".new", path)

    # -- fingerprints --------------------------------------------------------
    def _print(self, name: str, task: str) -> Print:
        if name not in self._prints:
            old = self._tasks.get(task, {}).get("inputs", {}).get(name)
            before = Print(old[0], old[1], old[2]) if old else None
            self._prints[name] = fingerprint(os.path.join(self.root, name), before)
        return self._prints[name]

    def forget_prints(self, names: Iterable[str]) -> None:
        for name in names:
            self._prints.pop(name, None)

    def reason_to_run(self, task: Task, ran: set[str], needed: set[str]) -> Optional[Reason]:
        """None if the task is up to date."""
        if Trait.ALWAYS in task:
            return Reason("always runs")
        known = self._tasks.get(task.name)
        if known is None:
            return Reason("never ran")
        if known["commands"] != [str(c) for c in task.commands]:
            return Reason("its commands changed")
        if absent := missing(self.root, task.outputs):
            return Reason("missing", ", ".join(absent))
        old: dict[str, list[Any]] = known["inputs"]
        now = expand(self.root, task.inputs)
        if added := sorted(set(now) - old.keys()):
            return Reason("new file", added[0])
        if removed := sorted(old.keys() - set(now)):
            return Reason("file is gone", removed[0])
        for name in now:
            if self._print(name, task.name).digest != old[name][2]:
                return Reason("changed", name)
        if again := sorted(ran & needed):
            if not task.inputs:
                return Reason("ran again", again[0])
        return None

    def remember(self, task: Task) -> None:
        names = expand(self.root, task.inputs)
        self._tasks[task.name] = {
            "commands": [str(c) for c in task.commands],
            "inputs": {name: self._print(name, task.name).as_list() for name in names},
        }

    def forget(self, name: str) -> None:
        self._tasks.pop(name, None)

    def save(self) -> None:
        self._write("state.json", self._tasks)

    # -- history -------------------------------------------------------------
    def history(self) -> list[dict[str, Any]]:
        return self._read("history.json", [])

    def log(self, run: str, when: str, outcomes: Iterable[Outcome]) -> None:
        entries = self.history()
        entries.append({
            "run": run, "when": when,
            "tasks": {o.task: o.status.name.lower() for o in outcomes if o.status is not Status.WAITING},
        })
        self._write("history.json", entries[-200:])
