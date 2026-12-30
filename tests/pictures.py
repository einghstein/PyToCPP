#!/usr/bin/env python3
"""Do translated programs draw the same charts as matplotlib?

Runs the cases of tests/cases/matplotlib with Python and as C++ and compares the PNG files. They need not be
equal, only alike: the size within 6 pixels, and a small mean difference where the sizes are the same.
Needs matplotlib and Pillow.

usage: pictures.py [filter ...] [-o FOLDER]     -o keeps the pictures: FOLDER/python and FOLDER/cpp
"""
import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parent.parent
MOST = 12.0                                      # mean difference of the pixels, of 255


def compare(case: Path, folder: Path) -> list[str]:
    env = dict(os.environ, MPLBACKEND="Agg", PYTHONPATH=str(ROOT))
    built = folder / "build" / case.stem
    subprocess.run([sys.executable, "-m", "pytocpp", str(case), "-o", str(built), "--build"], env=env, check=True, capture_output=True)
    for kind, command in (("python", [sys.executable, str(case)]), ("cpp", [str(built / case.stem)])):
        (folder / kind / case.stem).mkdir(parents=True, exist_ok=True)
        subprocess.run(command, cwd=folder / kind / case.stem, env=env, check=True, capture_output=True)
    wrong = []
    for theirs in sorted((folder / "python" / case.stem).glob("*.png")):
        name, ours = f"{case.stem}/{theirs.name}", folder / "cpp" / case.stem / theirs.name
        if not ours.exists():
            wrong.append(f"{name}: missing")
            continue
        a, b = (Image.open(p).convert("RGB") for p in (theirs, ours))
        if a.size == b.size:
            mean = ImageStat.Stat(ImageChops.difference(a, b).convert("L")).mean[0]
            print(f"{name}: mean difference {mean:.2f}")
            if mean > MOST:
                wrong.append(f"{name}: mean difference {mean:.2f}")
        else:
            print(f"{name}: {a.size} and {b.size}")
            if max(abs(a.width - b.width), abs(a.height - b.height)) > 6:
                wrong.append(f"{name}: {a.size} and {b.size}")
    return wrong


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("filter", nargs="*")
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    cases = [p for p in sorted((ROOT / "tests/cases/matplotlib").glob("*.py")) if "savefig" in p.read_text()
             and (not args.filter or any(f in p.name for f in args.filter))]
    with tempfile.TemporaryDirectory() as scratch, ThreadPoolExecutor(4) as pool:
        folder = (args.output or Path(scratch)).resolve()
        wrong = [w for found in pool.map(lambda c: compare(c, folder), cases) for w in found]
    print("\n".join(["", *wrong]) if wrong else f"{len(cases)} programs draw alike")
    return bool(wrong)


sys.exit(main())
