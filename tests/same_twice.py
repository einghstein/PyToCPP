#!/usr/bin/env python3
"""Is the C++ of a program always the same?

Translates every test case and example twice, in processes with other hash seeds and other
memory addresses, and compares the files.  A difference means that something depends on the
order of a set or on a reused id(), so that one of the two may be wrong.

usage: same_twice.py [filter ...] [-j N]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from run import find_cases

ROOT = Path(__file__).resolve().parent.parent


def translate(script: Path, flags: list[str], seed: str) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as out:
        done = subprocess.run([sys.executable, str(ROOT / "py2cpp"), str(script), "-o", out, *flags],
                              capture_output=True, text=True, env={**os.environ, "PYTHONHASHSEED": seed,
                                               "PYTHONPATH": str(script.parent / "site-packages")})
        files = {p.name: p.read_text() for p in Path(out).glob("*.[ch]pp")}
        if not files:                                   # a case that must be refused: compare the error
            files["error"] = done.stderr.strip()
        return files


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("filters", nargs="*")
    p.add_argument("-j", type=int, default=os.cpu_count() or 1)
    args = p.parse_args()
    jobs = [(c.name, c.main, c.flags) for c in find_cases(args.filters)]
    for main_file in [*ROOT.glob("examples/*.py"), *ROOT.glob("examples/*/main.py")]:
        name = str(main_file.relative_to(ROOT))
        if not args.filters or any(f in name for f in args.filters):
            jobs.append((name, main_file, []))

    def check(job: tuple[str, Path, list[str]]) -> str:
        name, script, flags = job
        one, two = (translate(script, flags, seed) for seed in ("1", "2"))
        differ = [f for f in sorted({*one, *two}) if one.get(f) != two.get(f)]
        return f"DIFFERS {name}: {', '.join(differ)}" if differ else ""

    with ThreadPoolExecutor(args.j) as pool:
        found = [line for line in pool.map(check, jobs) if line]
    print(*found, f"{len(jobs) - len(found)} of {len(jobs)} programs translate the same twice", sep="\n")
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
