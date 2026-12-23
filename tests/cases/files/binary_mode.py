"""open() with binary modes: reading, writing, seeking, and every complaint."""
import os
import sys
from pathlib import Path

path = "/tmp/pytocpp_binary_%d.bin" % os.getpid()


def attempt(label, action):
    try:
        print(label, "->", action())
    except FileNotFoundError as e:
        print(label, "FileNotFoundError", e.errno, e.strerror)
    except OSError as e:
        print(label, type(e).__name__, str(e).replace(path, "PATH"))
    except (ValueError, TypeError) as e:
        print(label, type(e).__name__, e)


with open(path, "wb") as f:
    print(f.write(b"line1\nline2\r\nline3"), f.tell(), f.mode, f.name == path)
    print(f.writable(), f.readable(), f.seekable(), f.closed)
    f.write(bytearray(b"\x00\xff"))
    attempt("write str", lambda: f.write("abc"))
    attempt("read writer", lambda: f.read())
    f.writelines([b"a", b"b\n"])
print(os.path.getsize(path), f.closed)
attempt("closed", lambda: f.write(b"x"))

with open(path, "rb") as f:
    print(f.read(5), f.tell(), f.readline(), f.readline(), f.readline(3), f.peek(1)[:1], f.read())
    print(f.read(), f.readline(), f.read(4))
    print(f.seek(-3, 2), f.read(), f.seek(2), f.read(3), f.seek(1, 1), f.read1(4))
    f.seek(0)
    print(f.readlines(), list(f))
    f.seek(0)
    for i, line in enumerate(f):
        print(i, line, len(line))
    f.seek(0)
    buffer = bytearray(8)
    print(f.readinto(buffer), buffer, next(f))
    attempt("negative", lambda: f.seek(-1))
    attempt("whence", lambda: f.seek(0, 9))
    attempt("read -5", lambda: f.read(-5))
    attempt("write reader", lambda: f.write(b"x"))
attempt("closed read", lambda: f.read())
attempt("closed line", lambda: f.readline())
attempt("closed seek", lambda: f.seek(0))
attempt("closed iter", lambda: list(f))

with open(path, "r+b") as f:
    print(f.mode, f.read(3))
    print(f.write(b"XY"), f.tell(), f.read(3))
    f.seek(0)
    print(f.read(), f.truncate(4), f.tell())
    f.seek(0)
    print(f.read())
with open(path, "ab+") as f:
    print(f.tell(), f.read())
    f.seek(0)
    f.write(b"zz")
    f.seek(0)
    print(f.read())
with open(path, "wb+") as f:
    f.write(bytes(range(256)) * 300)
    f.seek(70000)
    print(f.read(4), f.tell())
    f.seek(255)
    print(f.read(2))
    total = 0
    f.seek(0)
    while chunk := f.read(1000):
        total += sum(chunk)
    print(total)
attempt("exists", lambda: open(path, "xb"))
attempt("missing", lambda: open("/nonexistent", "rb"))
attempt("directory", lambda: open("/tmp", "rb"))
attempt("encoding", lambda: open(path, "rb", encoding="utf-8"))
attempt("both", lambda: open(path, "rbt"))
attempt("none", lambda: open(path, "b"))
attempt("unbuffered", lambda: open(path, "rb", 0).read(3))
attempt("text", lambda: open(path, "w").write("text"))

data = Path(path)
print(data.write_bytes(b"\x89PNG\r\n"), data.read_bytes(), data.stat().st_size)
with data.open("rb") as f:
    print(f.read(1))
for mode in ("wb", "rb", "r"):          # known at run time only
    with open(path, mode) as f:
        print(mode, f.mode, f.readable())
        if mode == "wb":
            f.write(b"dynamic\nbytes")
        else:
            print(f.read(3), f.readline(), [line for line in f])


def load(name, binary=False):
    with open(name, "rb" if binary else "r") as f:
        return f.read()


print(load(path), load(path, True))
with open(path, "wb") as f:
    f.write("caf\xe9 \u20ac\n".encode("utf-8"))
print(open(path, encoding="utf-8").read(), open(path, "rb").read())
attempt("ascii", lambda: open(path, encoding="ascii").read())
attempt("ascii line", lambda: open(path, encoding="ascii").readline())
with open(path, "w", encoding="utf-8-sig") as f:
    f.write("bom")
    f.write("\n")
print(open(path, "rb").read(), open(path, encoding="utf-8-sig").readlines())

print("text first", end="|", flush=True)
sys.stdout.buffer.write(b"raw \xe2\x82\xac\n")
sys.stdout.buffer.flush()
os.remove(path)
