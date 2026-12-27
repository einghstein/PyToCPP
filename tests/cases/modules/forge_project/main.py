# The example build tool: its parts used alone, and its command line on a small project.
import contextlib
import io
import os
import tempfile
from pathlib import Path

from forge import commands, files, report
from forge.cli import main as forge
from forge.clock import Clock, parse_duration
from forge.config import known_settings, load
from forge.errors import CommandFailed, ConfigError, CycleFound, ForgeError, UnknownTask
from forge.graph import closure, draw, select, waves
from forge.model import Command, Outcome, Reason, Status, Task, Trait
from forge.runner import Runner
from forge.schedule import Timetable
from forge.state import State

INI = """
[defaults]
timeout = 10
[variables]
who = World
out = made
[task all]
about = Everything
needs = hello up.*
[task hello]
inputs = src/*.txt !src/skip.txt
outputs = $out/hello.txt
run =
    @concat $out/hello.txt src/*.txt !src/skip.txt
    @count $out/hello.txt
[task up.per]
needs = hello
inputs = $out/hello.txt
outputs = $out/upper.txt
env.lc_all = C
run =
    ! tr a-z A-Z < made/hello.txt > made/upper.txt; echo "$FORGE_TASK for $LC_ALL"
[task up.side]
traits = tolerant
needs = up.per
run =
    @render src/letter.tpl $out/letter.txt day="Monday"   # a comment
    ! echo trouble; exit 3
[task tick]
every = 10m
traits = hidden, always
run = @echo tick
[task tock]
every = 25m
traits = hidden always
run = @fail tock
"""


def attempt(root: str, text: str) -> None:
    Path(root, "forge.ini").write_text(text)
    try:
        print("loaded", [t.name for t in load(root)])
    except ConfigError as e:
        print(f"{type(e).__name__}({e.task}): {e}")


def run(*argv: str) -> None:
    print("$ forge", *(a.replace(root + os.sep, "") for a in argv))
    code = forge(["-C", root, *argv])
    if code:
        print("-> exit code", code)


# -- small parts
for duration in ("90", "1.5m", "1h30m", "2d", "", "5x", "h"):
    try:
        print(duration, parse_duration(duration), end="; ")
    except ValueError as e:
        print(e, end="; ")
print()
clock = Clock("2026-12-31T23:50:00")
before = clock.minutes()
clock.sleep(15)
with clock.stopwatch() as seconds:
    pass
print(clock.now(), clock.minutes() - before, clock.is_fixed, seconds)
command = Command(3, ("sh", "-c", "ls | wc"), shell=True)
print(command, command.built_in, command.program, command < Command(4, ("@echo",)), hash(command) == hash(command))
task = Task("a.b", commands=[command], traits=Trait.HIDDEN | Trait.ALWAYS)
print(task.group, Trait.HIDDEN in task, Trait.TOLERANT in task, task.traits, [s.mark for s in Status], Reason("changed", "x"))
print(*report.table([("one", 1, 2.5), ("three", 10, 0.25)], ["name", "count", "size"]), sep="\n")
print(known_settings())
print(commands.usages()[:2])

with tempfile.TemporaryDirectory() as root:
    for bad in ("[task a]\nrun = @echo $nobody\n", "[task a]\nrun = @echo 'open\n", "[task a]\ntraits = lazy\n",
                "[job a]\n", "[task a]\ncolour = red\n", "[task a]\ntimeout = soon\n", "[task a]\nrun = @echo $ x\n",
                "[variables]\na = 1\nb = $a$a\n[task x]\nabout = $b\nrun = @echo $b\n"):
        attempt(root, bad)
    os.remove(os.path.join(root, "forge.ini"))
    try:
        load(root)
    except ForgeError as e:
        print("no forge.ini:", str(e).startswith("there is no forge.ini in "), e.exit_code)

    Path(root, "src").mkdir()
    for name, text in (("a.txt", "hello $who\n"), ("b.txt", "bye"), ("skip.txt", "no"), ("letter.tpl", "Dear $who, on $day $$5\n")):
        Path(root, "src", name).write_text(text)
    Path(root, "forge.ini").write_text(INI)
    project = load(root, {"who": "Eve"})
    print(len(project), project["up.per"], project.variables["who"])

    # -- graph
    graph = closure(project, select(project, ["all"]))
    print([sorted(graph[name]) for name in sorted(graph)], list(waves(graph)))
    print(*draw(graph, "all"), sep="\n")
    try:
        select(project, ["up.*", "helo"])
    except UnknownTask as e:
        print(e, e.name)
    try:
        list(waves({"a": {"b"}, "b": {"a"}}))
    except CycleFound as e:
        print(sorted(set(e.path)), e.exit_code)

    # -- files and commands
    print(files.expand(root, ["src/*", "!src/s*"]), files.missing(root, ["src/a.txt", "x", "y*"]))
    first = files.fingerprint(os.path.join(root, "src/a.txt"))
    print(first.size, first.digest, files.fingerprint(os.path.join(root, "src/a.txt"), first) is first)
    print(*files.changes({"a": "1\n2\n", "b": "x"}, {"a": "1\n3\n", "c": "y\n"}), sep="\n")
    place = commands.Workplace(Path(root).resolve(), project.variables)
    for words in (("@echo", "a", "b"), ("@write", "deep/er/x", "1", "2"), ("@copy", "src/?.txt", "deep/"), ("@fail",),
                  ("@copy", "nothing*", "x"), ("@copy", "x"), ("@nope",), ("@count", "../x"), ("@write", "../x", "y"),
                  ("@render", "src/letter.tpl", "l"), ("@count", "deep/*.txt")):
        try:
            print(words, repr(commands.run(place, words)))
        except CommandFailed as e:
            print(words, "failed:", e)
    print(files.remove(root, ["deep/a.txt", "deep/b.txt", "deep/er/x", "deep/none"]), os.path.exists(os.path.join(root, "deep")))

    # -- running
    seen: list[str] = []
    state = State(root)
    runner = Runner(project, state, Clock("2026-01-02T03:04"), jobs=3, listener=lambda o: seen.append(o.summary()))
    outcomes = runner.run(graph)
    print(*seen, sep="\n")
    print(report.totals(outcomes), {o.task: o.output for o in sorted(outcomes, key=lambda o: o.task)})
    state.log("r1", "2026-01-02T03:04:00", outcomes)
    print(state.reason_to_run(project["hello"], set(), set()), State(root).reason_to_run(project["hello"], set(), set()))
    print(Path(root, "made/upper.txt").read_text(), Path(root, "made/letter.txt").read_text(), sep="")
    ordered = sorted(outcomes, key=lambda o: o.task)
    print(report.as_xml(ordered, "r1", "now"), report.as_json(ordered[:1]), sep="")
    print(*report.month_view(State(root).history(), 2026, 1), sep="\n")

    times = Timetable(Clock("2026-12-26T08:00"), lambda t: t.name == "tick").run([project["tick"], project["tock"]], 60)
    print(times)

    # -- the command line
    os.environ["FORGE_NOW"] = "2026-12-26T10:00:00"
    run("list", "-a")
    run("run", "-j", "2")
    Path(root, "src/b.txt").write_text("changed")
    run("why", "hello", "up.*")
    run("run", "--diff", "-n")
    run("run", "--diff", "--report", os.path.join(root, "r.xml"))
    run("show", "--report", os.path.join(root, "r.xml"))
    run("run", "tock", "-v", "--report", os.path.join(root, "r.json"))
    print(Path(root, "r.json").read_text(), end="")
    run("graph", "--waves")
    run("watch", "--minutes", "30")
    run("show", "up.side")
    run("history", "--month", "2026-12")
    run("clean", "up.*")
    run("clean")
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.suppress(SystemExit):
        forge(["run", "--help"])
    print(printed.getvalue())
    with contextlib.redirect_stderr(printed):
        print(forge(["-C", root, "run", "helo"]), forge(["-C", root, "-D", "x", "list"]))
    print(printed.getvalue().splitlines()[-2:])
    print(Outcome("x", Status.FAILED, error="one\ntwo").summary())
