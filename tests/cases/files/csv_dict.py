import csv
import os
import sys

path = f"/tmp/pytocpp_csv_dict_{os.getpid()}.csv"
fields = ["city", "country", "people"]
data = [
    {"city": "Praha", "country": "CZ", "people": "1300000"},
    {"city": "Brno", "country": "CZ", "people": "380000"},
    {"city": "Wien", "country": "AT"},
]

with open(path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fields, restval="?")
    writer.writeheader()
    writer.writerow(data[0])
    writer.writerows(data[1:])
    try:
        writer.writerow({"city": "x", "zip": "1"})
    except ValueError as e:
        print(e)

totals: dict[str, int] = {}
with open(path, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    print(reader.fieldnames)
    for row in reader:
        print(row)
        if row["people"] != "?":
            totals[row["country"]] = totals.get(row["country"], 0) + int(row["people"])
    print(reader.line_num)
print(sorted(totals.items()))

short = ["1,2,3,4", "", "5", "6,7"]
for row in csv.DictReader(short, fieldnames=["a", "b"], restkey="rest"):
    print(row)
for r in csv.DictReader(["a,b,c", "1"], restval="-"):
    print(r, r["c"])

out = csv.DictWriter(sys.stdout, ["id", "score"], extrasaction="ignore", lineterminator="\n", delimiter="|")
out.writeheader()
for i in range(3):
    out.writerow({"id": i, "score": i * 1.5, "junk": 0})
print(out.fieldnames)

rows = list(csv.DictReader(open(path, newline="", encoding="utf-8")))
print(len(rows), [r["city"] for r in rows], rows[-1]["people"])
os.remove(path)
