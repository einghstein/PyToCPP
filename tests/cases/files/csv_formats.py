import csv
import os
import sys
from collections import defaultdict

path = f"/tmp/pytocpp_csvb_{os.getpid()}.csv"
rows = [("north", "apple", 3, 1.25), ("south", "pear, ripe", 10, 0.5), ("north", 'the "big" one', 1, 99.0), ("east", None, 0, 2.0)]
with open(path, "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["region", "product", "qty", "price"])
    for r in rows:
        writer.writerow(r)
with open(path, newline="") as f:
    print(repr(f.read()))
totals = defaultdict(float)
with open(path, newline="") as f:
    reader = csv.DictReader(f)
    for row in reader:
        totals[row["region"]] += int(row["qty"]) * float(row["price"])
    print(reader.fieldnames, reader.line_num)
print(dict(totals))
with open(path, newline="") as f:
    reader = csv.reader(f)
    header = next(reader)
    data = [dict(zip(header, r)) for r in reader]
print(header, data[1]["product"], len(data))
print(list(csv.reader(["a;b;'c;d'", "", "1;;3"], delimiter=";", quotechar="'")))
w = csv.writer(sys.stdout, delimiter="|", lineterminator="\n", quoting=csv.QUOTE_ALL)
w.writerow([1, 2.5, "x", True, None])
w = csv.writer(sys.stdout, quoting=csv.QUOTE_NONNUMERIC, lineterminator="\n")
w.writerows([[1, "a"], [2.5, 'q"q']])
short = list(csv.DictReader(["a,b,c", "1,2", "1,2,3,4"], restkey="extra", restval="?"))
print(short)
d = csv.DictWriter(sys.stdout, fieldnames=["a", "b"], extrasaction="ignore", restval="-", lineterminator="\n")
d.writeheader()
d.writerow({"a": 1, "z": 9})
try:
    csv.DictWriter(sys.stdout, fieldnames=["a"]).writerow({"a": 1, "zz": 2})
except ValueError as e:
    print("ValueError", e)
try:
    csv.writer(sys.stdout, quoting=csv.QUOTE_NONE).writerow(["a,b"])
except csv.Error as e:
    print("csv.Error", e)
os.remove(path)
