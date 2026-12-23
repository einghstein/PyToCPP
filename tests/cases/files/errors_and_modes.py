import os

path = "/tmp/pytocpp_modes_%d.txt" % os.getpid()


def attempt(label, action):
    try:
        print(label, "->", action())
    except FileNotFoundError as e:
        print(label, "FileNotFoundError", e.errno, e.strerror)
    except OSError as e:
        print(label, type(e).__name__, e if e.errno is None else e.strerror)
    except ValueError as e:
        print(label, type(e).__name__, e)


attempt("missing", lambda: open(path).read())
attempt("directory", lambda: open("/tmp").read())
attempt("bad mode", lambda: open(path, "q").read())
with open(path, "x") as f:
    f.write("a\r\nb\rc\n")
attempt("exists", lambda: open(path, "x").write("no"))
print(repr(open(path).read()))
with open(path, newline="") as raw:
    print(list(raw))
with open(path, "w", newline="\r\n") as f:
    f.write("x\ny\n")
print(os.path.getsize(path), open(path).readlines())

with open(path, "w+") as f:
    f.write("hello world")
    f.seek(0)
    print(f.read(5), f.tell())
    f.seek(6)
    f.write("W")
    f.seek(0, 2)
    f.write("!")
    f.seek(0)
    print(f.read())
with open(path, "r+") as f:
    first = f.read(5)
    f.seek(0)
    f.write(first.upper())
with open(path, "r") as f:
    print(f.read())
    attempt("write to reader", lambda: f.write("x"))
attempt("closed", lambda: f.read())

with open(path, "w", encoding="latin-1") as f:
    f.write("caf\xe9")
print(os.path.getsize(path), open(path, encoding="latin-1").read())
attempt("not utf-8", lambda: open(path, encoding="utf-8").read())
print(open(path, encoding="utf-8", errors="replace").read(), open(path, encoding="ascii", errors="ignore").read())

try:
    with open(path, "w") as f:
        f.write("partial")
        raise RuntimeError("inside with")
except RuntimeError as e:
    print(e, f.closed, open(path).read())
os.remove(path)
