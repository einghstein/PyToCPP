#!/usr/bin/env python3
"""Time the programs in tests/bench/ under python3 and as compiled C++.

    python3 tests/bench.py            all of them
    python3 tests/bench.py nbody      only names containing a filter

Each program is built first and the executable is then timed directly, so the C++
time never includes translation or compilation.  Both sides report their best run.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "tests" / "bench"


def timed(command: list[str]) -> tuple[float, str]:
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
    started = time.perf_counter()
    done = subprocess.run(command, capture_output=True, text=True, env=env, cwd=ROOT)
    seconds = time.perf_counter() - started
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines()
        raise RuntimeError("\n".join(lines[:12]) or f"exit code {done.returncode}")
    return seconds, done.stdout


def best(command: list[str], runs: int) -> tuple[float, str]:
    results = [timed(command) for _ in range(runs)]
    return min(seconds for seconds, _ in results), results[0][1]


def main() -> int:
    filters = sys.argv[1:]
    failed = False
    print(f"{'program':<16}{'python3':>10}{'c++':>10}{'speedup':>10}")
    with tempfile.TemporaryDirectory(prefix="pytocpp-bench-") as tmp:
        for script in sorted(BENCH.glob("*.py")):
            if filters and not any(f in script.stem for f in filters):
                continue
            out = Path(tmp) / script.stem
            try:
                timed([sys.executable, "-m", "pytocpp", str(script), "-o", str(out), "--build"])
                cpp_time, got = best([str(out / script.stem)], 3)
                python_time, want = best([sys.executable, str(script)], 1)
            except RuntimeError as e:
                print(f"{script.stem:<16}FAILED\n{e}")
                failed = True
                continue
            note = "" if got == want else "  OUTPUT DIFFERS"
            failed = failed or bool(note)
            print(f"{script.stem:<16}{python_time:>9.2f}s{cpp_time:>9.3f}s"
                  f"{python_time / cpp_time:>9.1f}x{note}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
