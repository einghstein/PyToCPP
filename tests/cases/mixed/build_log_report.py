"""A small build-log analyser: files, regex, json, csv, classes and threads together."""
import csv
import json
import os
import re
import sys
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass, field

ENTRY = re.compile(r"(?P<ts>\d+) (?P<level>INFO|WARN|ERROR) (?P<job>[\w-]+): (?P<text>.+)")


@dataclass
class Job:
    name: str
    lines: list = field(default_factory=list)
    levels: Counter = field(default_factory=Counter)

    @property
    def failed(self):
        return self.levels["ERROR"] > 0

    def add(self, ts, level, text):
        self.lines.append((ts, text))
        self.levels[level] += 1

    def duration(self):
        times = [t for t, _ in self.lines]
        return max(times) - min(times) if times else 0


class Analyser:
    def __init__(self):
        self.jobs = {}
        self.bad = []
        self.lock = threading.Lock()

    def feed(self, path):
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                m = ENTRY.fullmatch(line.rstrip("\n"))
                with self.lock:
                    if m is None:
                        self.bad.append(f"{os.path.basename(path)}:{number}")
                        continue
                    job = self.jobs.setdefault(m["job"], Job(m["job"]))
                    job.add(int(m["ts"]), m["level"], m["text"])

    def report(self):
        for name in sorted(self.jobs):
            job = self.jobs[name]
            yield name, "FAIL" if job.failed else "ok", job.duration(), dict(job.levels)


base = f"/tmp/pytocpp_combo_{os.getpid()}"
os.mkdir(base)
paths = []
for n in range(4):
    p = os.path.join(base, f"log{n}.txt")
    paths.append(p)
    with open(p, "w", encoding="utf-8") as f:
        for i in range(50):
            level = "ERROR" if (i * (n + 1)) % 49 == 48 else "WARN" if i % 10 == 0 else "INFO"
            print(1000 + i * (n + 2), level, f"job-{n}: step {i} took {i / 4}s", file=f)
        f.write("garbage – line\n")

a = Analyser()
threads = [threading.Thread(target=a.feed, args=(p,)) for p in paths]
for t in threads:
    t.start()
for t in threads:
    t.join()
print(sorted(a.bad))
for name, state, secs, levels in a.report():
    print(f"{name:<8}{state:>5}{secs:>6}  {sorted(levels.items())}")

summary = {name: {"state": state, "seconds": secs} for name, state, secs, _ in a.report()}
out = os.path.join(base, "summary.json")
with open(out, "w") as f:
    json.dump(summary, f, indent=1)
with open(out) as f:
    again = json.load(f)
print(again == summary, [k for k, v in again.items() if v["state"] == "FAIL"])

slow = defaultdict(float)
for job in a.jobs.values():
    for _, text in job.lines:
        if hit := re.search(r"took ([\d.]+)s", text):
            slow[job.name] += float(hit.group(1))
w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(["job", "total"])
w.writerows(sorted(slow.items()))
try:
    a.feed(os.path.join(base, "none.txt"))
except FileNotFoundError as e:
    print(type(e).__name__, e.filename == os.path.join(base, "none.txt"))
for name in os.listdir(base):
    os.unlink(os.path.join(base, name))
os.rmdir(base)
