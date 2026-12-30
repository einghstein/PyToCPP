#!/usr/bin/env python3
"""End-to-end tests: every program must behave the same under CPython and as C++.

    python3 tests/run.py                    everything
    python3 tests/run.py oop algorithms/lru  only cases whose name contains a filter
    python3 tests/run.py --failed           only what failed last time
    python3 tests/run.py --python-only      check the corpus itself, no C++

A case is ``cases/<group>/<name>.py``, or a folder ``cases/<group>/<name>/``
holding ``main.py``.  Comments at the very top of the main file configure it:

    # flags: --bigint          extra py2cpp options
    # stdin: 3\\n4\\n            text for standard input (escapes allowed, repeatable)
    # args: a "b c"            command line arguments of the program
    # expect-error: regex      translation must fail with a message matching this
    # expect-stderr: skip      do not compare the last line of stderr
    # timeout: 60              seconds for each run of the program
"""
from __future__ import annotations

import argparse
import ast
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "tests" / "cases"
KEEP_DIR = ROOT / "tests" / "out"
sys.path.insert(0, str(ROOT))

from pytocpp import build  # noqa: E402

# pygame programs: no window and no sound, the same for Python and C++.
os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYGAME_HIDE_SUPPORT_PROMPT="1")
os.environ["MPLBACKEND"] = "Agg"
PYGAME_WARNING = "ignore:Your system is avx2 capable:RuntimeWarning"
PHASES = ["translate", "compile", "run", "output"]  # plus 'python': the case is broken
MEMORY_KB = 6 << 20  # address space limit of a test program (1 GiB is its stack)


@dataclass
class Case:
    name: str                  # "oop/diamond"
    main: Path
    flags: list[str] = field(default_factory=list)
    args: list[str] = field(default_factory=list)
    stdin: str = ""
    expect_error: str | None = None
    check_stderr: bool = True
    timeout: float = 20.0

    @property
    def group(self) -> str:
        return self.name.split("/")[0]


@dataclass
class Result:
    case: Case
    phase: str = ""            # "" = passed
    message: str = ""          # one line
    detail: str = ""
    seconds: float = 0.0


@dataclass
class Outcome:
    stdout: str
    stderr: str
    code: int
    timed_out: bool = False

    @property
    def last_error_line(self) -> str:
        # AddressSanitizer announces itself because run_main switches to a big stack.
        notice = "WARNING: ASan doesn't fully support makecontext/swapcontext"
        lines = [x for x in self.stderr.splitlines() if x.strip() and notice not in x]
        return lines[-1].rstrip() if lines else ""


class Failure(Exception):
    def __init__(self, phase: str, message: str, detail: str = ""):
        super().__init__(message)
        self.phase, self.message, self.detail = phase, message, detail


# --------------------------------------------------------------------------
# Finding cases
# --------------------------------------------------------------------------
def load_case(name: str, main: Path) -> Case:
    case = Case(name, main)
    for line in main.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            break
        m = re.match(r"#\s*(flags|args|stdin|expect-error|expect-stderr|timeout):\s?(.*)$", line)
        if not m:
            continue
        key, value = m.groups()
        if key == "flags":
            case.flags += shlex.split(value)
        elif key == "args":
            case.args += shlex.split(value)
        elif key == "stdin":
            case.stdin += ast.literal_eval('"""' + value.replace('"', '\\"') + '"""')
        elif key == "expect-error":
            case.expect_error = value.strip()
        elif key == "expect-stderr":
            case.check_stderr = value.strip() != "skip"
        elif key == "timeout":
            case.timeout = float(value)
    return case


def find_cases(filters: list[str]) -> list[Case]:
    cases = []
    for group in sorted(p for p in CASES.iterdir() if p.is_dir()):
        for p in sorted(group.iterdir()):
            if p.is_file() and p.suffix == ".py":
                cases.append(load_case(f"{group.name}/{p.stem}", p))
            elif (p / "main.py").is_file():
                cases.append(load_case(f"{group.name}/{p.name}", p / "main.py"))
    if filters:
        cases = [c for c in cases if any(f in c.name or f == str(c.main) for f in filters)]
    return cases


def without_pygame(cases: list[Case]) -> str:
    """Why the pygame cases cannot run here, or ''."""
    if not any(c.group == "pygame" for c in cases):
        return ""
    try:
        build.sdl_flags()
    except build.BuildError as e:
        return str(e)
    found = subprocess.run([sys.executable, "-c", "import pygame"], capture_output=True, text=True)
    return "" if found.returncode == 0 else "python3 has no pygame to compare with"


def without_numpy(cases: list[Case]) -> str:
    """Why the numpy cases cannot run here, or ''."""
    if not any(c.group == "numpy" for c in cases):
        return ""
    found = subprocess.run([sys.executable, "-c", "import numpy; print(numpy.__version__)"], capture_output=True, text=True)
    if found.returncode != 0:
        return "python3 has no numpy to compare with"
    return "" if int(found.stdout.split(".")[0]) >= 2 else f"numpy {found.stdout.strip()} prints differently, version 2 is needed"


def without_matplotlib(cases: list[Case]) -> str:
    """Why the matplotlib cases cannot run here, or ''."""
    if not any(c.group == "matplotlib" for c in cases):
        return ""
    found = subprocess.run([sys.executable, "-c", "import matplotlib"], capture_output=True, text=True)
    return "" if found.returncode == 0 else "python3 has no matplotlib to compare with"


# --------------------------------------------------------------------------
# Running one case
# --------------------------------------------------------------------------
def execute(command: list[str], case: Case, env: dict[str, str], argv0: str | None = None,
            limit: bool = False) -> Outcome:
    """Run a program with the case's stdin; ``argv0`` is what it sees as argv[0]."""
    if argv0 is not None:
        setup = "ulimit -c 0; " + (f"ulimit -v {MEMORY_KB}; " if limit else "")
        command = ["bash", "-c", setup + 'exec -a "$0" "$@"', argv0, *command]
    with tempfile.TemporaryDirectory(prefix="pytocpp-cwd-") as cwd:
        proc = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, cwd=cwd,
        )
        try:
            out, err = proc.communicate(case.stdin.encode(), timeout=case.timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            timed_out = True
    return Outcome(
        out.decode(errors="backslashreplace"), err.decode(errors="backslashreplace"),
        proc.returncode, timed_out,
    )


def site_path(case: Case) -> list[str]:
    """A case can bring its own installed packages."""
    folder = case.main.parent / "site-packages"
    return [str(folder)] if folder.is_dir() else []


def run_python(case: Case, seed: str = "random") -> Outcome:
    env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8")
    if site_path(case):
        env["PYTHONPATH"] = os.pathsep.join(site_path(case))
    if case.group == "pygame":
        env["PYTHONWARNINGS"] = PYGAME_WARNING
    if case.group == "numpy":
        env["PYTHONWARNINGS"] = "ignore"                     # "RuntimeWarning: divide by zero": not printed in C++
    got = execute([sys.executable, str(case.main), *case.args], case, env)
    if got.timed_out:
        raise Failure("python", f"python3 takes longer than {case.timeout:g} s")
    if "SyntaxError" in got.last_error_line:
        raise Failure("python", got.last_error_line, got.stderr)
    return got


def translate(case: Case, work: Path) -> dict[str, str] | None:
    """Generated files, or None when the expected error was reported."""
    out = work / "cpp"
    command = [sys.executable, "-m", "pytocpp", str(case.main), "-o", str(out), "--traceback",
               *case.flags]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT), *site_path(case)]))
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              env=env, cwd=work, timeout=120)
    except subprocess.TimeoutExpired:
        raise Failure("translate", "the translator takes longer than 120 s") from None
    err = done.stderr
    clean = "Traceback (most recent call last)" not in err.split("error:")[0]
    if case.expect_error is not None:
        if done.returncode == 0:
            raise Failure("translate", f"no error, but expected one matching /{case.expect_error}/")
        if "TranslateError" not in err and done.returncode != 2:
            raise Failure("translate", "crash instead of a clean error: " + last_line(err), tail(err))
        message = err.split("Traceback (most recent call last)")[0]
        if not re.search(case.expect_error, message, re.I):
            raise Failure("translate", f"error does not match /{case.expect_error}/", message)
        if not re.search(r"\.py:\d+", message):
            raise Failure("translate", "error does not name file and line", message)
        return None
    if done.returncode != 0:
        head = err.split("Traceback (most recent call last)")[0].strip()
        if head and clean:
            raise Failure("translate", head.splitlines()[0], head)
        raise Failure("translate", "crash: " + last_line(err), tail(err))
    return {p.name: p.read_text(encoding="utf-8") for p in out.iterdir()
            if p.suffix in (".cpp", ".hpp")}


def compile_case(case: Case, files: dict[str, str], work: Path, setup: Setup) -> Path:
    try:
        exe = build.build_cached(files, setup.config, setup.runtime, case.main.stem)
    except build.CompileFailed as e:
        (work / "compile-errors.txt").write_text(e.output, encoding="utf-8")
        summary = build.summarize_errors(e.output)
        first = summary.splitlines()[0] if summary else str(e)
        raise Failure("compile", re.sub(r"^.*?error: ", "", first), summary) from None
    if setup.keep:
        shutil.copy2(exe, work / case.main.stem)
    return exe


def compare(case: Case, want: Outcome, got: Outcome) -> None:
    detail = []
    if want.stdout != got.stdout:
        diff = list(difflib.unified_diff(
            want.stdout.splitlines(), got.stdout.splitlines(), "python3", "c++", lineterm="", n=2))
        detail += diff[:40] + ([f"... {len(diff) - 40} more lines"] if len(diff) > 40 else [])
        if not diff:
            detail.append("(only line endings at the end of the output differ)")
    if got.stderr.strip() and (got.code != want.code or got.timed_out):
        detail += ["c++ stderr:", *("  " + x for x in got.stderr.strip().splitlines()[-8:])]
    text = "\n".join(detail)
    if got.timed_out:
        raise Failure("run", f"timeout after {case.timeout:g} s", text)
    if got.code != want.code:
        reason = f"signal {-got.code}" if got.code < 0 else f"exit code {got.code}"
        extra = f" ({got.last_error_line})" if got.last_error_line else ""
        raise Failure("run", f"{reason}, python3 gives {want.code}{extra}", text)
    if want.stdout != got.stdout:
        raise Failure("output", "stdout differs", text)
    if case.check_stderr and want.last_error_line != got.last_error_line:
        raise Failure("output", "last line of stderr differs",
                      f"- {want.last_error_line}\n+ {got.last_error_line}")


@dataclass
class Setup:
    config: build.Config
    runtime: build.Runtime | None
    keep: bool
    python_only: bool
    sanitized: bool


def run_case(case: Case, setup: Setup) -> Result:
    started = time.monotonic()
    result = Result(case)
    if setup.keep:
        work = KEEP_DIR / case.name
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
    else:
        work = Path(tempfile.mkdtemp(prefix="pytocpp-test-"))
    try:
        check(case, setup, work)
    except Failure as f:
        result.phase, result.message, result.detail = f.phase, f.message, f.detail
    except Exception as e:  # a problem in the runner must not hide other results
        result.phase, result.message = "translate", f"test runner: {type(e).__name__}: {e}"
    finally:
        if not setup.keep:
            shutil.rmtree(work, ignore_errors=True)
    result.seconds = time.monotonic() - started
    return result


def check(case: Case, setup: Setup, work: Path) -> None:
    want = None
    if case.expect_error is None:
        want = run_python(case)
    if setup.python_only:
        if want is None:
            return
        again = run_python(case, "1")
        if (again.stdout, again.code, again.last_error_line) != (
                want.stdout, want.code, want.last_error_line):
            raise Failure("python", "output changes from run to run")
        if want.code != 0 and case.group not in ("errors",) and "exit" not in case.name:
            raise Failure("python", f"exit code {want.code}: {want.last_error_line}", want.stderr)
        if len(want.stdout.splitlines()) < 3:
            raise Failure("python", "prints almost nothing")
        return
    files = translate(case, work)
    if files is None:
        return
    exe = compile_case(case, files, work, setup)
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
    got = execute([str(exe), *case.args], case, env, argv0=str(case.main),
                  limit=not setup.sanitized)
    if setup.keep:
        (work / "expected.txt").write_text(want.stdout, encoding="utf-8")
        (work / "actual.txt").write_text(got.stdout, encoding="utf-8")
        (work / "stderr.txt").write_text(got.stderr, encoding="utf-8")
    compare(case, want, got)


def last_line(text: str) -> str:
    lines = [x for x in text.splitlines() if x.strip()]
    return lines[-1].strip() if lines else "(no message)"


def tail(text: str, n: int = 14) -> str:
    return "\n".join(text.strip().splitlines()[-n:])


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------
def color(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text


def print_failure(r: Result, quiet: bool) -> None:
    print(f"{color('31', 'FAIL')} {r.case.name}  [{r.phase}] {r.message}")
    if r.detail and not quiet:
        for line in r.detail.splitlines():
            tint = {"+": "32", "-": "31"}.get(line[:1])
            print("    " + (color(tint, line) if tint else line))
    sys.stdout.flush()


def print_summary(results: list[Result], elapsed: float) -> None:
    phases = list(PHASES)
    if any(r.phase == "python" for r in results):
        phases.insert(0, "python")
    groups: dict[str, list[Result]] = {}
    for r in sorted(results, key=lambda r: r.case.name):
        groups.setdefault(r.case.group, []).append(r)
    header = f"\n{'group':<12}{'total':>7}{'pass':>7}" + "".join(f"{p:>11}" for p in phases)
    print(header)
    print("-" * (len(header) - 1))

    def row(label: str, rs: list[Result]) -> str:
        counts = [sum(r.phase == p for r in rs) for p in phases]
        passed = sum(not r.phase for r in rs)
        return f"{label:<12}{len(rs):>7}{passed:>7}" + "".join(f"{c or '.':>11}" for c in counts)

    for name, rs in groups.items():
        print(row(name, rs))
    print("-" * (len(header) - 1))
    print(row("all", results))
    for phase in phases:
        failed = sorted(r.case.name for r in results if r.phase == phase)
        if failed:
            print(f"\nfailed in {phase} ({len(failed)}):")
            for name in failed:
                print(f"  {name}")
    passed = sum(not r.phase for r in results)
    print(f"\n{passed} of {len(results)} passed in {elapsed:.0f} s")


def main() -> int:
    p = argparse.ArgumentParser(description="PyToCPP end-to-end tests.")
    p.add_argument("filter", nargs="*", help="run only cases whose group/name contains this")
    p.add_argument("-j", "--jobs", type=int, default=4, help="cases in parallel (default 4)")
    p.add_argument("--cxx", help="compiler: g++ or clang++")
    p.add_argument("--flags", default="-O1", help="C++ flags for the tests (default: -O1)")
    p.add_argument("--debug", action="store_true", help="-O0 -g with sanitizers")
    p.add_argument("--no-pch", action="store_true", help="do not precompile the runtime header")
    p.add_argument("--keep", action="store_true",
                   help="keep generated code, program and outputs in tests/out/<case>/")
    p.add_argument("--failed", action="store_true", help="only cases that failed in the last run")
    p.add_argument("--python-only", action="store_true",
                   help="only check that the cases work and are deterministic under python3")
    p.add_argument("-q", "--quiet", action="store_true", help="no diffs or compiler messages")
    p.add_argument("-v", "--verbose", action="store_true", help="also list passing cases")
    p.add_argument("--list", action="store_true", help="list the cases and stop")
    args = p.parse_args()

    cases = find_cases(args.filter)
    state = build.cache_dir() / "last-failures.json"
    if args.failed:
        try:
            names = set(json.loads(state.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            names = set()
        cases = [c for c in cases if c.name in names]
    for group, why_not in (("pygame", without_pygame), ("numpy", without_numpy), ("matplotlib", without_matplotlib)):
        reason = "" if args.list else why_not(cases)
        if reason:
            print(f"{group} cases skipped: {reason}")
            cases = [c for c in cases if c.group != group]
    if args.list:
        print("\n".join(c.name for c in cases))
        return 0
    if not cases:
        print("no matching cases")
        return 1

    opt, *extra = shlex.split(args.flags) or [""]
    config = build.Config(cxx=args.cxx, debug=args.debug, opt=opt or "-O0", extra=tuple(extra),
                          pch=not args.no_pch, jobs=2, timeout=600)
    runtime = None
    if not args.python_only:
        try:
            runtime = build.snapshot_runtime()
            config.compiler
        except build.BuildError as e:
            print(e)
            return 1
    setup = Setup(config, runtime, args.keep, args.python_only,
                  args.debug or "sanitize" in args.flags)

    started = time.monotonic()
    results: list[Result] = []
    try:
        with ThreadPoolExecutor(max(1, args.jobs)) as pool:
            futures = [pool.submit(run_case, c, setup) for c in cases]
            try:
                for future in as_completed(futures):
                    r = future.result()
                    results.append(r)
                    if r.phase:
                        print_failure(r, args.quiet)
                    elif args.verbose:
                        print(f"ok   {r.case.name}  {r.seconds:.1f} s", flush=True)
            except KeyboardInterrupt:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
    except KeyboardInterrupt:
        print("\ninterrupted")
    print_summary(results, time.monotonic() - started)
    if not args.python_only:
        state.parent.mkdir(parents=True, exist_ok=True)
        ran = {r.case.name for r in results}
        failed = {r.case.name for r in results if r.phase}
        try:
            failed |= set(json.loads(state.read_text(encoding="utf-8"))) - ran
        except (OSError, ValueError):
            pass
        state.write_text(json.dumps(sorted(failed)), encoding="utf-8")
        build.prune_caches()
    return 1 if any(r.phase for r in results) or len(results) < len(cases) else 0


if __name__ == "__main__":
    sys.exit(main())
