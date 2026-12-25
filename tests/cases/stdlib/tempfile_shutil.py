"""tempfile and shutil."""
import os
import shutil
import tempfile
from pathlib import Path


def tree(top: str) -> list[str]:
    found = []
    for folder, dirs, files in os.walk(top):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            found.append(f"{os.path.relpath(path, top)}:{os.path.getsize(path)}")
        for name in dirs:
            found.append(os.path.relpath(os.path.join(folder, name), top) + "/")
    return found


with tempfile.TemporaryDirectory(prefix="demo-", suffix=".d") as name:
    base = Path(name)
    print(base.name.startswith("demo-"), base.name.endswith(".d"), base.is_dir(), base.parent == Path(tempfile.gettempdir()))
    (base / "src" / "deep" / "er").mkdir(parents=True)
    (base / "src" / "a.txt").write_text("hello\n")
    (base / "src" / "deep" / "b.bin").write_bytes(bytes(range(200)) * 3000)
    (base / "src" / "deep" / "er" / "skip.me").write_text("x")
    print(tree(name))
    print(os.path.relpath(shutil.copy(base / "src" / "a.txt", base / "copy.txt"), name))
    print(os.path.relpath(shutil.copy2(str(base / "copy.txt"), str(base / "src" / "deep")), name))
    shutil.copytree(base / "src", base / "all")
    shutil.copytree(base / "src", base / "some", ignore=lambda folder, names: {n for n in names if n.endswith(".me")})
    print(tree(str(base / "all")), tree(str(base / "some")))
    print((base / "all" / "deep" / "b.bin").read_bytes() == (base / "src" / "deep" / "b.bin").read_bytes())
    print(os.path.relpath(shutil.move(str(base / "copy.txt"), str(base / "some")), name))
    shutil.move(base / "all", base / "moved")
    print(sorted(p.name for p in base.iterdir()))
    for action in (lambda: shutil.copyfile(base / "src/a.txt", base / "src/a.txt"), lambda: shutil.copytree(base / "src", base / "some"),
                   lambda: shutil.rmtree(base / "nothing"), lambda: shutil.rmtree(base / "src" / "a.txt"),
                   lambda: shutil.copy("missing.txt", name), lambda: shutil.move(str(base / "src"), str(base / "src" / "deep"))):
        try:
            action()
            print("no error")
        except (shutil.Error, OSError) as e:
            print(type(e).__name__, e.errno, str(e).replace(name, "T"))
    shutil.rmtree(base / "nothing", ignore_errors=True)
    outside = base / "outside"
    outside.mkdir()
    (outside / "keep").write_text("k")
    shutil.rmtree(base / "moved")
    print(tree(name))
    for folder, dirs, files in os.walk(name, topdown=False):
        print(os.path.relpath(folder, name), sorted(dirs) if folder == name else len(files), end="; ")
    print()
print(os.path.exists(name))

with tempfile.NamedTemporaryFile("w+", suffix=".txt", encoding="utf-8") as f:
    f.write("one\ntwö\n")
    f.flush()
    print(Path(f.name).read_text(encoding="utf-8").split(), f.name.endswith(".txt"), f.mode)
    f.seek(0)
    print([line.strip() for line in f], f.tell())
    path = f.name
print(os.path.exists(path), f.closed)
g = tempfile.NamedTemporaryFile(delete=False)
g.write(b"\x00\x01")
g.close()
print(os.path.getsize(g.name))
os.remove(g.name)
with tempfile.TemporaryFile() as t:
    t.write(b"abc")
    t.seek(1)
    print(t.read())
box = tempfile.TemporaryDirectory()
Path(box.name, "x").write_text("1")
where = box.name
box.cleanup()
print(os.path.exists(where), repr(box) == f"<TemporaryDirectory {where!r}>")
print(shutil.which("sh") is not None, shutil.which("no-such-program"), tempfile.gettempprefix())
left = tempfile.mkdtemp()
print(os.listdir(left), os.path.isdir(left))
shutil.rmtree(left)
size = shutil.get_terminal_size((90, 30))
print(size.columns > 0, size[1] > 0)
