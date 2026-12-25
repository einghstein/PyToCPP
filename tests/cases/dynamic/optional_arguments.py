"""Methods of runtime objects whose type is dynamic, with their optional arguments."""
import os
import queue
import random
import re
import tempfile
import threading
from pathlib import Path
from typing import Any


def same(x: Any) -> Any:
    return x


with tempfile.TemporaryDirectory() as folder:
    values: list[Any] = [Path(folder), 1, "x"]
    base = values[0]
    p = same(base / "a" / "b.txt")
    p.parent.mkdir(parents=True, exist_ok=True)
    print(p.write_text("žluť\n", encoding="utf-8"), p.read_text(encoding="utf-8"), p.read_bytes())
    print(p.read_text("latin-1", errors="replace") == p.read_text(encoding="latin-1"))
    p.touch(exist_ok=True)
    try:
        p.touch(exist_ok=False)
    except FileExistsError as e:
        print(type(e).__name__)
    with p.open("a", encoding="utf-8", newline="\n") as f:
        f.write("more\n")
    with p.open() as f:
        print(f.readlines())
    print([q.name for q in p.parents][:1], p.relative_to(base).as_posix(), hasattr(p, "read_text"), hasattr(p, "frob"))
    print(sorted(q.relative_to(base).as_posix() for q in base.rglob("*")))
    p.unlink()
    p.unlink(missing_ok=True)
    try:
        p.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        print("FileNotFoundError", os.path.basename(str(e.filename)))
m = same(re.match(r"(\w)(\d)?", "a"))
print(m.groups(), m.groups("-"), m.groups(default="?"), same(re.match(r"(?P<x>a)(?P<y>b)?", "a")).groupdict(default="none"))
rng = same(random.Random(4))
print(len(rng.sample([1, 2], 3, counts=[2, 2])), sorted(rng.sample(["a"], k=2, counts=[5])))
s = same(threading.Semaphore(0))
s.release(2)
s.release(n=1)
print(s.acquire(), s.acquire(blocking=False), s.acquire(), s.acquire(False))
q = same(queue.Queue())
q.put(1)
q.shutdown(immediate=True)
try:
    q.get()
except queue.ShutDown:
    print("shut down")
