"""Employee records: reading, grouping, reporting, in a plain scripting style."""
import csv, io, statistics, string, re, os, sys
from collections import Counter, defaultdict, namedtuple, deque
from datetime import date
DATA = """name,dept,salary,start,skills
Ann Lee,eng,7200,2019-03-01,python;c++;sql
Bob Ray,eng,6100,2021-07-15,python
Cy Young,ops,4800,2018-01-20,bash;sql
Di Fox,ops,5100,2022-11-05,
Ed Roe,hr,4300,2020-02-29,excel;sql
Flo May,eng,,2023-05-30,go;python
"""
Employee = namedtuple("Employee", ["name", "dept", "salary", "start", "skills"])
def load(text):
    people, bad = [], []
    for n, row in enumerate(csv.DictReader(io.StringIO(text)), 2):
        try:
            people.append(Employee(row["name"], row["dept"], int(row["salary"]), date.fromisoformat(row["start"]), set(filter(None, row["skills"].split(";")))))
        except ValueError as e:
            bad.append((n, str(e)))
    return people, bad
people, bad = load(DATA)
print(len(people), bad)
by_dept = defaultdict(list)
for p in people: by_dept[p.dept].append(p)
width = max(len(p.name) for p in people)
print(f"{'name':<{width}} | {'dept':^5} | {'salary':>8} | years")
print("-" * (width + 28))
for dept, staff in sorted(by_dept.items(), key=lambda kv: (-len(kv[1]), kv[0])):
    for p in sorted(staff, key=lambda p: p.salary, reverse=True):
        years = (date(2024, 1, 1) - p.start).days / 365.25
        print(f"{p.name:<{width}} | {p.dept:^5} | {p.salary:>8,} | {years:.1f}")
    pay = [p.salary for p in staff]
    print(f"{'':<{width}}   mean {statistics.mean(pay):.2f}, median {statistics.median(pay)}, {'stdev %.1f' % statistics.stdev(pay) if len(pay) > 1 else 'n/a'}")
skills = Counter(s for p in people for s in p.skills)
print(skills.most_common(1), sorted(skills.items(), key=lambda t: (-t[1], t[0])), sum(skills.values()), skills["none"])
raised = [p._replace(salary=round(p.salary * 1.05)) for p in people if p.dept != "hr"]
print([r.salary for r in raised], {p.name.split()[0]: p.salary for p in raised if "sql" in p.skills})
common = set.intersection(*(p.skills for p in people if p.dept == "ops" and p.skills)); print(sorted(common), set().union(*(p.skills for p in people)) >= common)
initials = ["".join(w[0] for w in p.name.split()) for p in people]; print("/".join(initials).lower(), *initials, sep=", ")
table = str.maketrans(string.ascii_lowercase, string.ascii_lowercase[13:] + string.ascii_lowercase[:13]); print("hello".translate(table), string.capwords("the end of it"))
out = io.StringIO(); w = csv.writer(out); w.writerow(Employee._fields)
for p in people[:2]: w.writerow([*p[:3], p.start.strftime("%d/%m/%y"), ";".join(sorted(p.skills))])
print(out.getvalue().replace("\r\n", "\n"), end="")
lo, hi = min(people, key=lambda p: p.start), max(people, key=lambda p: p.start); print(lo.name, hi.name, hi.start > lo.start, (hi.start - lo.start).days // 30)
matrix = [[(r * c) % 7 for c in range(5)] for r in range(4)]; print([sum(col) for col in zip(*matrix)], [max(r) for r in matrix], sum(map(sum, matrix)), [*map(list, zip(*matrix))][1])
window = deque(maxlen=3); avgs = []
for x in [4, 8, 15, 16, 23, 42]: window.append(x); avgs.append(round(sum(window) / len(window), 2))
print(avgs, sorted("Mississippi", key=lambda c: (-"Mississippi".count(c), c))[:4], "%05.1f|%-6s|%+d|%x|%%" % (3.14159, "ab", 5, 255))
words = re.findall(r"[a-z']+", "It's the end -- the END, isn't it?".lower()); print(words, dict(Counter(words)), re.sub(r"(\w)(\w*)", lambda m: m[1].upper() + m[2], "ab cde"), os.path.splitext("a/b.tar.gz"))
