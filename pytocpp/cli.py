"""Command line interface: ``python3 -m pytocpp program.py`` or ``./py2cpp program.py``."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from . import __version__, build
from .errors import TranslateError
from .model import Options

EXIT_OK = 0
EXIT_USAGE = 1          # bad file names, protected output folder, no compiler
EXIT_TRANSLATE = 2      # the program uses something that cannot be translated
EXIT_CRASH = 3          # a bug in PyToCPP
EXIT_COMPILE = 4        # the C++ compiler rejected the generated code

MARKER = ".pytocpp.json"

# The command goes by two names; help and messages use the one that was typed.
COMMAND = "pytocpp" if os.path.basename(sys.argv[0]) == "pytocpp" else "py2cpp"

EPILOG = f"""\
examples:
  {COMMAND} game.py                    only translate: write game_cpp/game.cpp, compile nothing
  {COMMAND} game.py --build            also compile it to game_cpp/game
  {COMMAND} game.py --run              translate, compile and run (cached)
  {COMMAND} game.py --run -- 10 fast   the same, with arguments for the program
  {COMMAND} game.py --types            show the inferred type of every variable
"""


class UsageError(Exception):
    pass


def parse_args(argv: list[str]) -> argparse.Namespace:
    program_args: list[str] = []
    if "--" in argv:
        cut = argv.index("--")
        argv, program_args = argv[:cut], argv[cut + 1 :]
    p = argparse.ArgumentParser(
        prog=COMMAND,
        description="Translate a Python 3.13 program (and the modules it imports) into C++20.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("script", help="the main .py file, or a folder containing __main__.py or main.py")
    p.add_argument("-o", "--output", metavar="DIR", help="output folder (default: <name>_cpp)")
    p.add_argument("--force", action="store_true",
                   help="write into the output folder even if PyToCPP did not create it")
    mode = p.add_argument_group("what to do")
    mode.add_argument("--build", action="store_true", help="compile the result to an executable")
    mode.add_argument("--run", action="store_true",
                      help="translate, compile and run; arguments for the program go after --")
    mode.add_argument("--types", action="store_true", help="print the inferred types and stop")
    lang = p.add_argument_group("translation")
    lang.add_argument("--bigint", action="store_true",
                      help="integers of unlimited size (slower; default: 64 bits, overflow is an error)")
    lang.add_argument("--fast-float", action="store_true",
                      help="a variable holding both int and float becomes float "
                           "(faster, but 1 may print as 1.0)")
    lang.add_argument("--trust-annotations", action="store_true",
                      help="annotations naming your classes, lists, dicts and sets are promises: faster, "
                           "but a value of another type raises TypeError where Python goes on")
    comp = p.add_argument_group("compiling")
    comp.add_argument("--cxx", metavar="COMPILER", help="g++, clang++ or a path (default: first found)")
    comp.add_argument("--debug", action="store_true",
                      help="-O0 -g with address and undefined-behaviour sanitizers instead of -O2")
    comp.add_argument("--copy-runtime", action="store_true",
                      help="copy the pyrt headers into the output folder so that it is self-contained")
    p.add_argument("--traceback", action="store_true", help="show the Python traceback of internal errors")
    p.add_argument("--version", action="version", version=f"PyToCPP {__version__}")
    args, unknown = p.parse_known_args(argv)
    if unknown:
        hint = "; arguments for the program go after --" if args.run else ""
        p.error(f"unrecognized arguments: {' '.join(unknown)}{hint}")
    args.program_args = program_args
    if program_args and not args.run:
        p.error("arguments after -- are for the program and need --run")
    if args.run and (args.build or args.output or args.copy_runtime):
        p.error("--run keeps its files in the cache; do not combine it with --build, -o or --copy-runtime")
    if args.types and (args.run or args.build):
        p.error("--types only prints types; do not combine it with --run or --build")
    return args


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        return run(args)
    except TranslateError as e:
        print(render_error(e, args.script), file=sys.stderr)
        if args.traceback:
            raise
        return EXIT_TRANSLATE
    except (UsageError, build.BuildError) as e:
        print(f"{COMMAND}: {e}", file=sys.stderr)
        return EXIT_USAGE
    except build.CompileFailed as e:
        report_compile_failure(e)
        return EXIT_COMPILE
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        sys.stderr.close()
        return EXIT_USAGE
    except Exception as e:
        if args.traceback:
            raise
        what = f"{type(e).__name__}: {e}".strip(": ")
        print(f"{COMMAND}: internal error: {what}\n"
              "  This is a bug in PyToCPP, not in your program. "
              "Run again with --traceback for details.", file=sys.stderr)
        return EXIT_CRASH


def run(args: argparse.Namespace) -> int:
    script = find_script(args.script)
    options = Options(bigint=args.bigint, fast_float=args.fast_float, trust_annotations=args.trust_annotations)
    name = program_name(script)
    if args.run:
        exe = cached_executable(script, name, options, config_of(args))
        sys.stdout.flush()
        sys.stderr.flush()
        if args.debug:  # reference cycles are never freed; do not report them
            os.environ.setdefault("ASAN_OPTIONS", "detect_leaks=0")
        # The program replaces this process: stdin, signals and exit code pass through.
        os.execv(exe, [args.script, *args.program_args])
    if args.types:
        from .infer import dump_types

        text = dump_types(infer(script, options))
        print(text if text is not None else "", end="" if (text or "").endswith("\n") else "\n")
        return EXIT_OK

    out = Path(args.output) if args.output else Path(f"{name}_cpp")
    check_output_dir(out, args.force)
    files = translate(script, options)
    write_output(out, files, script)
    if args.copy_runtime:
        copy_runtime(out)
    cpp_files = [str(out / f) for f in sorted(files) if f.endswith(".cpp")]
    print(f"wrote {', '.join(str(out / f) for f in sorted(files))}")

    config = config_of(args)
    exe = out / name
    include = None if args.copy_runtime else display_path(build.runtime_dir())
    command = build.shell_command(
        cpp_files, str(exe), config, include, build.uses_threads(files.values()),
        build.uses_sdl(files.values()),
    )
    if not args.build:
        print(f"compile with:\n  {command}")
        return EXIT_OK
    try:
        build.build([out / f for f in files if f.endswith(".cpp")], exe, config)
    except build.CompileFailed as e:
        e.command = [command]
        raise
    print(f"built {exe}")
    return EXIT_OK


def config_of(args: argparse.Namespace) -> build.Config:
    return build.Config(cxx=args.cxx, debug=args.debug)


# --------------------------------------------------------------------------
# Translation
# --------------------------------------------------------------------------
def find_script(given: str) -> Path:
    path = Path(given)
    if path.is_dir():
        for candidate in ("__main__.py", "main.py"):
            if (path / candidate).is_file():
                return path / candidate
        raise UsageError(f"{given} is a folder without __main__.py or main.py")
    if not path.is_file():
        raise UsageError(f"no such file: {given}")
    if path.suffix != ".py":
        raise UsageError(f"{given} is not a .py file")
    return path


def program_name(script: Path) -> str:
    return script.resolve().parent.name if script.stem == "__main__" else script.stem


def infer(script: Path, options: Options):
    from .infer import infer_program

    sys.setrecursionlimit(20_000)  # deeply nested expressions
    try:
        return infer_program(str(script), options)
    except SyntaxError as e:
        if e.filename and os.path.abspath(e.filename).startswith(os.path.dirname(__file__)):
            raise  # our own stubs or code
        error = TranslateError(f"invalid Python: {e.msg}", path=e.filename or str(script))
        error.line, error.col = e.lineno, max(0, (e.offset or 1) - 1)
        raise error from None


def translate(script: Path, options: Options) -> dict[str, str]:
    """All generated files: name -> contents."""
    program = infer(script, options)
    from .codegen import generate

    return dict(generate(program))


def cached_executable(script: Path, name: str, options: Options, config: build.Config) -> str:
    """The compiled program, reused when no source file, option or tool changed."""
    runtime = build.snapshot_runtime()
    comp = config.compiler
    key = hashlib.sha256(repr((
        str(script.resolve()), options, comp, config.flags(), runtime.key, translator_key(),
    )).encode()).hexdigest()[:32]
    record = build.cache_dir() / "run" / f"{key}.json"
    try:
        saved = json.loads(record.read_text(encoding="utf-8"))
        if os.path.getsize(saved["exe"]) == saved["size"] and saved["sources"] == fingerprint(saved["sources"]):
            os.utime(Path(saved["exe"]).parent)
            return saved["exe"]
    except (OSError, ValueError, KeyError):
        pass
    program = infer(script, options)
    from .codegen import generate

    files = dict(generate(program))
    exe = str(build.build_cached(files, config, runtime, name))
    paths = [os.path.abspath(m.path) for m in program.modules]
    # Folder listings too: a new helper.py may shadow what `import helper` meant.
    folders = {os.path.dirname(p) for p in paths}
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(
        json.dumps({"exe": exe, "size": os.path.getsize(exe), "sources": fingerprint([*paths, *folders])}), encoding="utf-8"
    )
    build.prune_caches()
    return exe


def fingerprint(paths) -> dict[str, str]:
    out = {}
    for p in paths:
        if os.path.isdir(p):
            data = "\n".join(sorted(n for n in os.listdir(p) if "." not in n or n.endswith(".py")))
            out[p] = hashlib.sha256(data.encode()).hexdigest()
        elif os.path.isfile(p):
            out[p] = hashlib.sha256(Path(p).read_bytes()).hexdigest()
        else:
            out[p] = "missing"
    return out


def translator_key() -> str:
    """Changes whenever PyToCPP itself does."""
    root = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.py*")):
        if p.suffix in (".py", ".pyi"):
            stat = p.stat()
            h.update(f"{p}:{stat.st_mtime_ns}:{stat.st_size}\n".encode())
    return h.hexdigest()


# --------------------------------------------------------------------------
# Output folder
# --------------------------------------------------------------------------
def check_output_dir(out: Path, force: bool) -> None:
    """Refuse to overwrite anything that is not our own, unchanged output."""
    if out.exists() and not out.is_dir():
        raise UsageError(f"{out} exists and is not a folder")
    if force or not out.is_dir() or not any(out.iterdir()):
        return
    try:
        hashes = json.loads((out / MARKER).read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        raise UsageError(
            f"{out} is not empty and was not created by PyToCPP; "
            "choose another folder with -o, or use --force"
        ) from None
    for name, digest in hashes.items():
        path = out / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise UsageError(
                f"{path} was edited after it was generated; "
                "choose another folder with -o, or use --force to overwrite it"
            )


def write_output(out: Path, files: dict[str, str], script: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    marker = out / MARKER
    try:
        old = json.loads(marker.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        old = {}
    for name in old:  # left over from an earlier version of the program
        stale = out / name
        if name not in files and stale.is_file():
            stale.unlink()
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")
    marker.write_text(json.dumps({
        "generator": f"PyToCPP {__version__}",
        "source": str(script),
        "files": {n: hashlib.sha256(t.encode()).hexdigest() for n, t in sorted(files.items())},
    }, indent=2) + "\n", encoding="utf-8")


def copy_runtime(out: Path) -> None:
    shutil.copytree(build.runtime_dir() / "pyrt", out / "pyrt", dirs_exist_ok=True)


# --------------------------------------------------------------------------
# Messages
# --------------------------------------------------------------------------
def display_path(path) -> str:
    """Relative when the file is below the working directory."""
    p = os.path.abspath(path)
    cwd = os.getcwd()
    return os.path.relpath(p, cwd) if p.startswith(cwd.rstrip("/") + "/") else str(path)


def render_error(e: TranslateError, script: str) -> str:
    path = e.path or (script if e.line is not None else None)
    if path is None:
        text = f"{script}: error: {e.message}"
    else:
        line = source_line(path, e.line)
        column = None
        if line is not None and e.col is not None:
            # ast counts UTF-8 bytes; people count characters
            column = len(line.encode()[: e.col].decode(errors="ignore"))
        where = display_path(path)
        if e.line is not None:
            where += f":{e.line}"
            if e.col is not None:
                where += f":{(column if column is not None else e.col) + 1}"
        text = f"{where}: error: {e.message}"
        if line is not None and line.strip():
            text += f"\n    {line.rstrip()}"
            if column is not None:
                pad = "".join("\t" if c == "\t" else " " for c in line[:column])
                text += f"\n    {pad}^"
    if e.hint:
        text += f"\n  hint: {e.hint}"
    return text


def source_line(path: str, number: Optional[int]) -> Optional[str]:
    if number is None:
        return None
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").split("\n")
    except (OSError, UnicodeDecodeError):
        return None
    return lines[number - 1] if 0 < number <= len(lines) else None


def report_compile_failure(e: build.CompileFailed) -> None:
    log = build.cache_dir() / "last-compile-errors.txt"
    command = " ".join(e.command)
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"{command}\n\n{e.output}\n", encoding="utf-8")
        where = f"  full log: {log}\n"
    except OSError:
        where = ""
    print(
        f"{COMMAND}: the C++ compiler rejected the generated code.\n"
        "  This is a bug in PyToCPP, not in your program.\n\n"
        f"{build.summarize_errors(e.output)}\n\n"
        f"  command: {command}\n{where}",
        end="", file=sys.stderr,
    )
