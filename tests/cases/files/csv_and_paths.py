import csv
import os
from pathlib import Path

base = Path("/tmp") / f"pytocpp_acc_{os.getpid()}"
base.mkdir(parents=True, exist_ok=True)
people = base / "people.csv"
with open(people, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "age", "note"])
    w.writerows([["Ann", 31, 'says "hi"'], ["Bob", 4.5, "a,b"], ["Cy", None, "two\nlines"]])
print(repr(people.read_text()))
with open(people, newline="") as f:
    rows = list(csv.reader(f))
print(rows, len(rows))
with people.open(newline="") as f:
    for row in csv.DictReader(f):
        print(row["name"], row["age"] or "-", sorted(row))
out = base / "sub" / "deep" / "o.tsv"
out.parent.mkdir(parents=True)
with out.open("w", newline="") as f:
    d = csv.DictWriter(f, fieldnames=["k", "v"], delimiter="\t", lineterminator="\n")
    d.writeheader()
    for i, k in enumerate("abc"):
        d.writerow({"k": k, "v": i * 1.5})
print(out.read_text().splitlines(), out.name, out.stem, out.suffix, out.parent.name)
print(sorted(str(p.relative_to(base)) for p in base.rglob("*")), [p.name for p in sorted(base.glob("*.csv"))])
print(out.exists(), (base / "nope").exists(), out.is_file(), base.is_dir(), Path("a") / "b" / ".." / "c")
print(out.with_suffix(".txt").name, Path("x/y.tar.gz").suffixes, Path("/a/b").parts, repr(Path("q")), Path("a/b") == Path("a") / "b")
try:
    (base / "missing.txt").read_text()
except FileNotFoundError as e:
    print("missing", e.errno)
total = {p: p.stat().st_size for p in base.rglob("*") if p.is_file()}
print(sorted(total.values()))
for p in sorted(base.rglob("*"), reverse=True):
    if p.is_dir():
        p.rmdir()
    else:
        p.unlink()
base.rmdir()
print(base.exists())
