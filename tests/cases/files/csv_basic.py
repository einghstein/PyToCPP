import csv
import os

path = f"/tmp/pytocpp_csv_basic_{os.getpid()}.csv"

with open(path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["name", "qty", "price"])
    w.writerow(("apple, red", 3, 0.5))
    w.writerow(['say "hi"', 0, 1e20])
    w.writerow(["two\nlines", -1, 2.0])
    w.writerow([None, True, ""])
    w.writerows([[str(i), str(i * i), "x"] for i in range(3)])
    n = w.writerow([""])
    print(n)

with open(path, newline="") as f:
    print(repr(f.read()))

with open(path, newline="") as f:
    r = csv.reader(f)
    header = next(r)
    print(header, r.line_num)
    for row in r:
        print(r.line_num, row, len(row))

lines = ["a;b;'c;d'", "  e; f;'g''h'", "", "'open", "still';z"]
for row in csv.reader(lines, delimiter=";", quotechar="'", skipinitialspace=True):
    print(row)
print(list(csv.reader(["x\ty\t\"q\"", "žluťoučký\tkůň\t"], delimiter="\t")))

for quoting in [csv.QUOTE_MINIMAL, csv.QUOTE_ALL, csv.QUOTE_NONNUMERIC, csv.QUOTE_NONE]:
    with open(path, "w", newline="") as f:
        out = csv.writer(f, quoting=quoting, lineterminator="\n")
        out.writerow(["a", 1, 2.5, None, ""])
        try:
            out.writerow(["has,comma"])
        except csv.Error as e:
            print("error:", e)
    print(open(path).read(), end="")

try:
    for row in csv.reader(["a\nb"]):
        print(row)
except csv.Error as e:
    print("error:", e)
os.remove(path)

import sys

out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(map(str, [1, 2]))
out.writerow(x * x for x in range(4))
out.writerow({"k": 1, "l": 2}.keys())
out.writerow("ab")
