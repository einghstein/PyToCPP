"""Binary files handed around: parameters, fields, lists, generators, threads and with blocks."""
import json
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator, Optional

BASE = Path("/tmp") / ("pytocpp_handed_%d" % os.getpid())
BASE.mkdir()


def chunks(f: BinaryIO, size: int = 4) -> Iterator[bytes]:
    while True:
        piece = f.read(size)
        if not piece:
            return
        yield piece


def copy(source, target, size=3):
    total = 0
    for piece in iter(lambda: source.read(size), b""):
        total += target.write(piece)
    return total


class Log:
    def __init__(self, path: Path):
        self.file = open(path, "ab")
        self.last: Optional[bytes] = None

    def line(self, *parts: bytes) -> "Log":
        self.last = b" ".join(parts) + b"\n"
        self.file.write(self.last)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.file.close()
        print("closed", self.file.closed, exc[0])
        return False


@contextmanager
def replacing(path: Path):
    part = path.with_suffix(".part")
    with part.open("wb") as f:
        yield f
    os.replace(part, path)


a, b = BASE / "a.bin", BASE / "b.bin"
with replacing(a) as f:
    f.write(b"0123456789" * 2)
print(a.exists(), a.with_suffix(".part").exists(), a.stat().st_size)
with a.open("rb") as f:
    print(list(chunks(f)), f.tell())
with open(a, "rb") as src, open(b, "wb") as dst:
    print(copy(src, dst), src.closed, dst.closed)
print(src.closed, dst.closed, b.read_bytes() == a.read_bytes())
for _ in range(2):
    with Log(BASE / "log") as log:
        log.line(b"one", b"two").line(b"three")
print((BASE / "log").read_bytes().splitlines(), log.last)

files = [open(BASE / f"n{i}", "w+b") for i in range(3)]
for i, f in enumerate(files):
    f.write(bytes([i]) * (i + 1))
for f in files:
    f.seek(0)
print([f.read() for f in files])
for f in files:
    f.close()
by_kind = {"text": open(b, "r"), "bytes": open(b, "rb")}
print({k: f.read(3) for k, f in by_kind.items()})
for f in by_kind.values():
    f.close()


def worker(i: int) -> None:
    with open(BASE / f"t{i}", "wb") as f:
        for n in range(200):
            f.write(n.to_bytes(2, "big") * i)


threads = [threading.Thread(target=worker, args=(i,)) for i in range(1, 4)]
for t in threads:
    t.start()
for t in threads:
    t.join()
print([(BASE / f"t{i}").stat().st_size for i in range(1, 4)], (BASE / "t2").read_bytes()[-4:])
(BASE / "data.json").write_bytes(json.dumps({"k": [1, "é"]}, ensure_ascii=False).encode())
with open(BASE / "data.json", "rb") as f:
    print(json.load(f), json.loads((BASE / "data.json").read_bytes()))
try:
    with open(BASE / "x", "wb") as f:
        json.dump([1], f)
except TypeError as e:
    print("TypeError", e)
try:
    with open(BASE / "x", "wb") as f:
        print("text", file=f)
except TypeError as e:
    print("TypeError", e)
f: Optional[BinaryIO] = None
try:
    f = open(BASE / "missing", "rb")
except FileNotFoundError as e:
    print(e.errno, e.strerror, f is None)
finally:
    if f:
        f.close()
big = bytes(range(256)) * 5000
(BASE / "big").write_bytes(big)
view = bytearray(100_000)
with open(BASE / "big", "rb") as f:
    n = f.readinto(view)
    print(n, bytes(view[:n]) == big[:n], f.tell(), len(f.read()), f.read())
out = getattr(sys.stdout, "buffer")
for p in sorted(BASE.iterdir()):
    p.unlink()
BASE.rmdir()
print(BASE.exists())
