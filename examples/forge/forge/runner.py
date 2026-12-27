"""Runs the tasks of a graph, several at a time."""
from __future__ import annotations

import os
import subprocess
import threading
import traceback
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Callable, Optional

from . import commands
from .clock import Clock
from .config import Project
from .errors import CommandFailed
from .files import changes, expand, snapshot
from .graph import sorter
from .model import Command, Outcome, Reason, Status, Task, Trait
from .state import State

Listener = Callable[[Outcome], None]


class Runner:
    def __init__(self, project: Project, state: State, clock: Clock, *, jobs: int = 1, keep_going: bool = False,
                 force: bool = False, dry: bool = False, listener: Optional[Listener] = None) -> None:
        self.project = project
        self.state = state
        self.clock = clock
        self.jobs = max(1, jobs)
        self.keep_going = keep_going
        self.force = force
        self.dry = dry
        self.listener = listener
        self.outcomes: dict[str, Outcome] = {}
        self._place = commands.Workplace(Path(project.root).resolve(), project.variables)
        self._printing = threading.Lock()                     # sys.stdout belongs to everybody
        self._stopped = False

    # -- one task --------------------------------------------------------------
    def _execute(self, task: Task, command: Command) -> str:
        if command.built_in:
            with self._printing:
                return commands.run(self._place, command.words)
        env = {**os.environ, **task.env, "FORGE_TASK": task.name}
        try:
            done = subprocess.run(command.words, cwd=self.project.root, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=task.timeout)
        except FileNotFoundError:
            raise CommandFailed(command.program, "no such program") from None
        except subprocess.TimeoutExpired as e:
            raise CommandFailed(str(command), f"took longer than {e.timeout:g} seconds") from None
        if done.returncode < 0:
            raise CommandFailed(str(command), f"stopped by signal {-done.returncode}", done.stdout)
        if done.returncode:
            raise CommandFailed(str(command), f"exit code {done.returncode}", done.stdout)
        return done.stdout

    def _run_task(self, task: Task, reason: Reason) -> Outcome:
        outcome = Outcome(task.name, reason=reason)
        before = snapshot(self.project.root, expand(self.project.root, task.outputs))
        with self.clock.stopwatch() as seconds:
            try:
                for command in task.commands:
                    outcome.output += self._execute(task, command)
            except CommandFailed as e:
                outcome.status = Status.FAILED
                outcome.error = str(e)
                outcome.output += e.output
            except Exception:
                outcome.status = Status.FAILED
                outcome.error = traceback.format_exc().splitlines()[-1]
            else:
                outcome.status = Status.DONE
        outcome.seconds = seconds[0]
        outcome.changed = changes(before, snapshot(self.project.root, expand(self.project.root, task.outputs)))
        return outcome

    # -- all of them -------------------------------------------------------------
    def _decide(self, task: Task, needed: set[str]) -> Optional[Outcome]:
        """An outcome if the task need not run."""
        bad = [n for n in sorted(needed) if not self.outcomes[n].status.good and Trait.TOLERANT not in self.project[n]]
        if bad:
            return Outcome(task.name, Status.SKIPPED, error=f"{bad[0]} {self.outcomes[bad[0]].status.value}")
        if self._stopped:
            return Outcome(task.name, Status.SKIPPED, error="stopped after a failure")
        ran = {name for name, o in self.outcomes.items() if o.status is Status.DONE}
        reason = Reason("forced") if self.force else self.state.reason_to_run(task, ran, needed)
        if reason is None:
            return Outcome(task.name, Status.FRESH)
        if self.dry:
            return Outcome(task.name, Status.DONE, reason=reason)
        return None

    def _finish(self, outcome: Outcome) -> None:
        task = self.project[outcome.task]
        self.outcomes[outcome.task] = outcome
        if outcome.status is Status.DONE and not self.dry:
            self.state.forget_prints(expand(self.project.root, task.outputs))
            self.state.remember(task)
        elif outcome.status is Status.FAILED:
            self.state.forget(task.name)
            if not self.keep_going and Trait.TOLERANT not in task:
                self._stopped = True
        if self.listener is not None:
            with self._printing:
                self.listener(outcome)

    def run(self, graph: dict[str, set[str]]) -> list[Outcome]:
        order = sorter(graph)
        running: dict[Future[Outcome], str] = {}
        with ThreadPoolExecutor(max_workers=self.jobs) as pool:
            while order.is_active():
                for name in sorted(order.get_ready()):
                    task = self.project[name]
                    decided = self._decide(task, graph[name])
                    if decided is not None:
                        self._finish(decided)
                        order.done(name)
                    else:
                        reason = Reason("forced") if self.force else self.state.reason_to_run(
                            task, {n for n, o in self.outcomes.items() if o.status is Status.DONE}, graph[name])
                        running[pool.submit(self._run_task, task, reason or Reason("changed meanwhile"))] = name
                if running:
                    finished, _ = wait(running, return_when=FIRST_COMPLETED)
                    for future in sorted(finished, key=lambda f: running[f]):
                        name = running.pop(future)
                        self._finish(future.result())
                        order.done(name)
        if not self.dry:
            self.state.save()
        return [self.outcomes[name] for name in graph if name in self.outcomes]
