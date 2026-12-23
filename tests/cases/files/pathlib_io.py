import os
from pathlib import Path

root = Path(f"/tmp/pytocpp_pathlib_{os.getpid()}")
(root / "src" / "pkg").mkdir(parents=True, exist_ok=True)
root.mkdir(exist_ok=True)
try:
    root.mkdir()
except FileExistsError as e:
    print("exists:", e.strerror)

n = (root / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")
print(n)
(root / "src" / "pkg" / "util.py").write_text("x = 1\ny = 2\n")
(root / "src" / "pkg" / "notes.md").write_text("čaj\n")
(root / ".hidden").touch()
(root / ".hidden").touch()

with (root / "data.txt").open("w") as f:
    f.write("one\ntwo\n")
with open(root / "data.txt", "a") as f:
    print("three", file=f)
with (root / "data.txt").open() as f:
    for line in f:
        print(line.strip())
print((root / "data.txt").read_text().split(), (root / "data.txt").stat().st_size)


def show(paths):
    return sorted(str(p.relative_to(root)) for p in paths)


print(show(root.iterdir()))
print(show(root.glob("*")))
print(show(root.glob("src/*.py")))
print(show(root.glob("**/*.py")))
print(show(root.rglob("*.[mp]?")))
print(show(root.rglob("[!a-t]*")))
print(show(root.glob("**")))
print(show(root.glob("*/")))
print(show(root.glob("src/pkg/notes.md")), show(root.glob("nothing/*")))

total = 0
for path in sorted(root.rglob("*")):
    if path.is_file():
        total += path.stat().st_size
    print(path.name, path.is_file(), path.is_dir(), path.exists(), path.suffix)
print(total)

moved = (root / "data.txt").rename(root / "moved.txt")
print(moved.name, moved.exists(), (root / "data.txt").exists())
print(os.path.exists(moved), os.path.getsize(moved), os.path.isdir(root), sorted(os.listdir(root)))

try:
    (root / "missing").read_text()
except FileNotFoundError as e:
    print(e.strerror)
try:
    (root / "missing").unlink()
except OSError as e:
    print(type(e).__name__)
(root / "missing").unlink(missing_ok=True)
try:
    (root / "src").rmdir()
except OSError as e:
    print(e.strerror)

print(Path.cwd().is_absolute(), Path("x").absolute() == Path.cwd() / "x", Path("x").resolve().name)
print((root / "src" / ".." / "moved.txt").resolve().name, Path("~/q").expanduser() == Path.home() / "q")

for path in sorted(root.rglob("*"), reverse=True):
    if path.is_dir():
        path.rmdir()
    else:
        path.unlink()
os.remove(root / "nothing") if (root / "nothing").exists() else None
root.rmdir()
print(root.exists())
