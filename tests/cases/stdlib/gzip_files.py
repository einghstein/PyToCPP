"""gzip: bytes and files."""
import gzip
import io
import os
import tempfile


def show(name, f):
    try:
        print(name, f())
    except (OSError, EOFError, ValueError, TypeError) as e:
        print(name, type(e).__name__, str(e).split(": ")[0])


text = b"line one\nline two\r\nlast" * 40
for level in (0, 1, 6, 9):
    packed = gzip.compress(text, level, mtime=1_700_000_000)
    print(level, len(packed), packed[:12], gzip.decompress(packed) == text)
packed = gzip.compress(b"abc", mtime=0)
print(packed, gzip.decompress(packed + gzip.compress(b"def") + b"\0\0"), gzip.decompress(b""))
show("magic", lambda: gzip.decompress(b"abcdef"))
show("short", lambda: gzip.decompress(packed[:-3]))
show("header", lambda: gzip.decompress(packed[:5]))
show("crc", lambda: gzip.decompress(packed[:-8] + b"\1" + packed[-7:]))
show("length", lambda: gzip.decompress(packed[:-4] + b"\1" + packed[-3:]))

with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "notes.txt.gz")
    with gzip.open(path, "wt", encoding="utf-8") as f:
        print(f.write("příliš\n"), f.writable(), f.readable())
        f.writelines(["žluťoučký\n", "kůň\n"])
    with open(path, "rb") as raw:
        head = raw.read()
    print(head[:4], head[8:20], gzip.decompress(head).decode())
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            print(repr(line))
    with gzip.open(path, "ab") as f:
        print(f.write(b"more\r\nlines"))
    with gzip.open(path) as f:
        print(f.read(8), f.tell(), f.readline(), f.seek(0), len(f.read()), f.read())
    with gzip.open(path, "rt", encoding="utf-8") as f:
        print(f.read().splitlines(), f.closed)
    print(f.closed)
    show("closed", lambda: f.read())
    show("exists", lambda: gzip.open(path, "xb").close() and None or "opened")
    show("missing", lambda: gzip.open(os.path.join("no", "such.gz")))
    show("mode", lambda: gzip.open(path, "rbt"))
    show("encoding", lambda: gzip.open(path, "rb", encoding="utf-8"))
    with gzip.open(path, "rb") as f:
        show("write", lambda: f.write(b"x"))

memory = io.BytesIO()
with gzip.GzipFile(filename="name.gz", mode="wb", fileobj=memory, mtime=5) as f:
    for i in range(1000):
        f.write(b"%d," % i)
print(memory.getvalue()[:20], len(gzip.decompress(memory.getvalue())))
memory.seek(0)
with gzip.GzipFile(fileobj=memory) as f:
    print(f.read(20), [len(x) for x in f.readlines()])
print(issubclass(gzip.BadGzipFile, OSError))
