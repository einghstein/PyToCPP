"""The command line."""
from __future__ import annotations

import argparse
import os
import pprint
import secrets
import sys
import uuid
from typing import Any, Callable, Optional

from . import __version__, commands, report
from .clock import Clock
from .config import Project, load
from .errors import ForgeError
from .files import describe, expand, remove
from .graph import closure, draw, select, waves
from .model import Outcome, Status, Task, Trait
from .runner import Runner
from .schedule import Timetable
from .state import State


def _variables(pairs: list[str]) -> dict[str, str]:
    values = {}
    for pair in pairs:
        name, equals, value = pair.partition("=")
        if not equals:
            raise ForgeError(f"write -D NAME=VALUE, not {pair!r}")
        values[name] = value
    return values


def _run_id(clock: Clock) -> str:
    if clock.is_fixed:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"forge:{clock.now().isoformat()}"))[:8]
    return uuid.uuid4().hex[:8]


def cmd_list(project: Project, args: argparse.Namespace) -> int:
    rows = [(t.name, len(t.commands), " ".join(t.needs) or "-", t.description) for t in project
            if args.all or Trait.HIDDEN not in t]
    print(*report.table(rows, ["task", "commands", "needs", "about"]), sep="\n")
    return 0


def cmd_run(project: Project, args: argparse.Namespace) -> int:
    clock = Clock()
    state = State(project.root)

    def show(outcome: Outcome) -> None:
        if args.quiet and outcome.status.good:
            return
        print(outcome.summary())
        if args.verbose or outcome.status is Status.FAILED:
            for line in outcome.output.splitlines():
                print("    " + line)
        if args.diff:
            for line in outcome.changed:
                print("  | " + line)

    runner = Runner(project, state, clock, jobs=args.jobs, keep_going=args.keep_going, force=args.force,
                    dry=args.dry_run, listener=show)
    outcomes = runner.run(closure(project, select(project, args.tasks or ["all"])))
    print(report.totals(outcomes))
    run, when = _run_id(clock), clock.now().isoformat()
    if not args.dry_run:
        state.log(run, when, outcomes)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(report.as_xml(outcomes, run, when) if args.report.endswith(".xml") else report.as_json(outcomes) + "\n")
    return 1 if any(o.status is Status.FAILED and Trait.TOLERANT not in project[o.task] for o in outcomes) else 0


def cmd_graph(project: Project, args: argparse.Namespace) -> int:
    names = select(project, args.tasks or ["all"])
    graph = closure(project, names)
    if args.waves:
        for number, wave in enumerate(waves(graph), 1):
            print(f"{number}. {' '.join(wave)}")
        return 0
    for name in names:
        print(*draw(graph, name, lambda n: f"{n} [{len(project[n].commands)}]"), sep="\n")
    return 0


def cmd_why(project: Project, args: argparse.Namespace) -> int:
    state = State(project.root)
    for name in select(project, args.tasks):
        reason = state.reason_to_run(project[name], set(), set())
        print(f"{name}: {reason or 'up to date'}")
        if args.files:
            for path in expand(project.root, project[name].inputs):
                print("  " + describe(project.root, path))
    return 0


def cmd_clean(project: Project, args: argparse.Namespace) -> int:
    state = State(project.root)
    gone: list[str] = []
    for name in select(project, args.tasks or ["*"]):
        gone += remove(project.root, expand(project.root, project[name].outputs))
        state.forget(name)
    state.save()
    print(f"removed {len(gone)} files" + (": " + ", ".join(gone) if gone else ""))
    return 0


def cmd_history(project: Project, args: argparse.Namespace) -> int:
    entries = State(project.root).history()
    now = Clock().now()
    if args.month:
        year, _, month = args.month.partition("-")
        print(*report.month_view(entries, int(year), int(month)), sep="\n")
    else:
        for entry in entries[-args.last:]:
            failed = [name for name, status in entry["tasks"].items() if status == "failed"]
            print(entry["run"], entry["when"], f"{len(entry['tasks'])} tasks", "failed: " + ", ".join(failed) if failed else "ok")
        print(f"{len(entries)} runs until {now:%d %b %Y}")
    return 0


def cmd_watch(project: Project, args: argparse.Namespace) -> int:
    clock = Clock()
    state = State(project.root)

    def work(task: Task) -> bool:
        outcomes = Runner(project, state, clock, force=args.force).run(closure(project, [task.name]))
        return all(o.status.good for o in outcomes)

    repeated = [task for task in project if task.every]
    for time, name, worked in Timetable(clock, work).run(repeated, args.minutes):
        print(time, name, "ok" if worked else "failed")
    return 0


def cmd_show(project: Project, args: argparse.Namespace) -> int:
    if args.report:
        for name, result in report.read_xml(args.report):
            print(f"{name}: {result}")
        return 0
    pprint.pprint({name: project[name] for name in select(project, args.tasks or ["*"])}, width=100)
    print("variables:", pprint.pformat(project.variables))
    return 0


def cmd_doctor(project: Project, args: argparse.Namespace) -> int:
    width = max(len(name) for name, _ in report.doctor(project.root))
    for name, value in report.doctor(project.root):
        print(f"{name:.<{width + 3}} {value}")
    for name, usage in commands.usages():
        print(f"  {name} {usage}")
    if args.token:
        print("token:", secrets.token_hex(args.token))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="forge", description="Runs the tasks of forge.ini in the right order.")
    parser.add_argument("--version", action="version", version=f"forge {__version__}")
    parser.add_argument("-C", "--directory", default=".", metavar="DIR", help="where forge.ini is")
    parser.add_argument("-D", "--define", action="append", default=[], metavar="NAME=VALUE", help="set a variable")
    actions = parser.add_subparsers(dest="action", required=True, metavar="ACTION")

    def add(name: str, function: Callable[[Project, argparse.Namespace], int], about: str,
            tasks: Optional[str] = None) -> argparse.ArgumentParser:
        sub = actions.add_parser(name, help=about, description=about)
        sub.set_defaults(function=function)
        if tasks:
            sub.add_argument("tasks", nargs=tasks, metavar="TASK", help="names or patterns like 'docs.*'")
        return sub

    add("list", cmd_list, "show the tasks").add_argument("-a", "--all", action="store_true", help="hidden ones, too")
    run = add("run", cmd_run, "run tasks and all they need", "*")
    run.add_argument("-j", "--jobs", type=int, default=1, metavar="N", help="tasks at the same time (default: %(default)s)")
    run.add_argument("-k", "--keep-going", action="store_true", help="go on after a failure")
    run.add_argument("-f", "--force", action="store_true", help="run everything")
    run.add_argument("-n", "--dry-run", action="store_true", help="only say what would run")
    noise = run.add_mutually_exclusive_group()
    noise.add_argument("-v", "--verbose", action="store_true", help="show all output")
    noise.add_argument("-q", "--quiet", action="store_true", help="show only problems")
    run.add_argument("--diff", action="store_true", help="show how the outputs changed")
    run.add_argument("--report", metavar="FILE", help="write FILE.xml or FILE.json")
    add("graph", cmd_graph, "show what needs what", "*").add_argument("--waves", action="store_true",
                                                                      help="what can run together")
    add("why", cmd_why, "say why tasks would run", "+").add_argument("--files", action="store_true", help="list the inputs")
    add("clean", cmd_clean, "remove the outputs", "*")
    history = add("history", cmd_history, "show earlier runs")
    history.add_argument("--last", type=int, default=5, metavar="N")
    history.add_argument("--month", metavar="YYYY-MM", help="as a calendar")
    watch = add("watch", cmd_watch, "run repeated tasks when they are due")
    watch.add_argument("--minutes", type=int, default=60)
    watch.add_argument("-f", "--force", action="store_true")
    add("show", cmd_show, "show tasks in full, or a report", "*").add_argument("--report", metavar="FILE.xml")
    add("doctor", cmd_doctor, "facts for a bug report").add_argument("--token", type=int, default=0, metavar="BYTES")
    return parser


def main(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    try:
        project = load(args.directory, _variables(args.define))
        function: Callable[[Project, Any], int] = args.function
        return function(project, args)
    except ForgeError as e:
        print(f"forge: {e}", file=sys.stderr)
        return e.exit_code
    except KeyboardInterrupt:
        print("forge: stopped", file=sys.stderr)
        return 130
