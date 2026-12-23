import os
from pathlib import Path, PurePath

samples = ["", ".", "a/b/c.txt", "/usr//local/./lib/", "//net/share", "///x", ".bashrc", "archive.tar.gz", "a..b", "name.", "žluť/kůň.md"]
for s in samples:
    p = Path(s)
    print(repr(s), p, repr(p), p.name, p.stem, p.suffix, p.suffixes, p.parts, p.anchor)
    print("  ", p.parent, [str(q) for q in p.parents], p.is_absolute(), p.as_posix(), len(p.parents))

base = Path("project")
full = base / "src" / "main.py"
print(full, "root" / base, base / Path("/abs"), Path("a", "b/c", base))
print(full.parent.parent, full.parents[0], full.parents[-1], full.with_name("x.c"), full.with_suffix(".o"), full.with_stem("app"))
print(full.with_suffix(""), Path("README").with_suffix(".md"), full.joinpath("x", "y"))
print(full.relative_to(base), full.relative_to("project/src"), full.is_relative_to("src"))
print(full == Path("project//src/main.py"), full != base, full == "project/src/main.py", bool(Path("")))
print(full.match("*.py"), full.match("src/*.py"), full.match("/*.py"), full.match("*/*/*/*"))

for bad in ["relative", "suffix", "name"]:
    try:
        if bad == "relative":
            full.relative_to("other")
        elif bad == "suffix":
            full.with_suffix("txt")
        else:
            Path(".").with_name("x")
    except ValueError as e:
        print("ValueError:", e)

paths = [Path(x) for x in ["b/2", "a/10", "a/9", "a", "B", "a-b/c"]]
print(sorted(paths))
print(max(paths), min(paths), paths[0] < paths[1])
seen = {Path("a"), Path("a/"), Path("./a"), Path("b")}
print(len(seen), sorted(str(p) for p in seen))
sizes: dict[Path, int] = {}
for i, p in enumerate(paths):
    sizes[p] = i
print(sizes[Path("a/9")], f"{full}|{full.name!r}")

q = PurePath("/etc", "hosts")
print(q, repr(q), repr(q.parent), q.name)

print(os.path.join(full, "z"), os.path.basename(full), os.path.splitext(full), os.fspath(full))
items = [full, base]
for item in items:
    print(str(item).upper(), item.parts[-1])

pieces = ["x", "y", "z.txt"]
print(Path(*pieces), Path(*pieces).parts[1:], PurePath(*pieces).suffix, full.parents[1], sorted(paths, key=lambda p: p.name)[:2])
