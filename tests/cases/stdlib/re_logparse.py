import re

LOG = """\
2026-01-05 10:22:01 INFO  [auth] user=alice ip=10.0.0.1 ok
2026-01-05 10:23:40 ERROR [db] timeout after 30s
2026-01-06 08:00:00 WARN  [auth] user=bob ip=192.168.1.20 retry=3
garbage line
"""

LINE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>[\d:]+) (?P<level>\w+)\s+\[(?P<mod>[^\]]+)\] (?P<msg>.*)$",
    re.MULTILINE,
)

counts: dict[str, int] = {}
for m in LINE.finditer(LOG):
    counts[m.group("level")] = counts.get(m["level"], 0) + 1
    print(m.group("date", "level"), m.start("msg"), m.end("msg"))
    print(m.groupdict())
    pairs = dict((k, v) for k, v in re.findall(r"(\w+)=(\S+)", m["msg"]))
    print(pairs)
print(counts)
first = LINE.search(LOG)
if first:
    print(first)
    print(first.groups())
    print(first.expand(r"\g<level>:\g<mod> at \2"))
    print(first.lastindex, first.lastgroup, first.re.pattern[:10], first.pos, first.endpos)
print(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", LOG))
print(re.findall(r"(\d+)\.(\d+)", LOG))
print(re.split(r"\s*[\[\]]\s*", "a [b] c[d]e"))
print(re.split(r"(\W+)", "one, two; three"))
print(re.split(r"(a)|b", "xaybz", maxsplit=2))
print(re.match(r"garbage", LOG), re.search(r"^garbage.*", LOG, re.M))
