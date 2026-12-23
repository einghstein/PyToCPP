import re
from collections import Counter

LOG = """2024-01-05 12:00:01 [INFO] server: started on port 8080
2024-01-05 12:00:07 [ERROR] db: timeout after 30s (host=10.0.0.5)
bad line here
2024-01-06 08:15:42 [WARN] cache: miss ratio 0.75
2024-01-06 09:00:00 [ERROR] db: refused (host=192.168.1.20)"""

line_re = re.compile(r"^(?P<date>\d{4}-\d\d-\d\d) (?P<time>[\d:]+) \[(?P<level>[A-Z]+)\] (?P<src>\w+): (?P<msg>.*)$")
levels = Counter()
for line in LOG.splitlines():
    m = line_re.match(line)
    if not m:
        print("skip", repr(line))
        continue
    levels[m["level"]] += 1
    d = m.groupdict()
    print(d["src"], m.group("level", "time"), m.span("msg"), len(m.groups()))
    host = re.search(r"host=((?:\d{1,3}\.){3}\d{1,3})", line)
    print(host.group(1) if host else None)
print(levels.most_common())

TOKEN = re.compile(r"\s*(?:(\d+\.?\d*)|(.))")
def tokens(text):
    for number, op in TOKEN.findall(text):
        yield float(number) if number else op
print(list(tokens("3 + 4.5*(2 - 1)")))

print(re.sub(r"(\w+)@(\w+)\.com", r"\2 at \1", "bob@site.com, amy@corp.com"))
print(re.sub(r"\d+", lambda m: str(int(m.group()) * 2), "a1 b22 c333", count=2))
print(re.split(r"[,;]\s*", "a, b;c,d"), re.split(r"(-)", "1-2-3"), re.split(r"x*", "axbc"))
print(re.findall(r"\b\w", "the quick brown"), re.findall(r"(a)(b)?", "ab a"), re.subn("a", "b", "banana"))
print(re.fullmatch(r"[a-z]+", "abc1"), re.match("(a)|(b)", "b").groups(), re.escape("a.b*c"))
print([m.start() for m in re.finditer("(?=aa)", "aaaa")], re.search(r"(?i)HELLO", "say Hello").group())
print(re.sub(r"(?<=\d)(?=(\d{3})+$)", ",", "1234567"), re.findall(r"(?<!\$)\b\d+", "$5 10 $20 30"))
print(re.search(r"(['\"])(.*?)\1", """x = 'it "is" ok'""").group(2), re.findall(r"^\w+", "ab cd\nef", re.M))
print(re.sub(r"\s+", " ", "  many   spaces \n here ").strip(), bool(re.search(r"é\w", "caféx")))
pattern = re.compile(r"""
    (\d+)   # number
    \s*
    (kg|g)  # unit
""", re.VERBOSE | re.IGNORECASE)
print([(int(n), u.lower()) for n, u in pattern.findall("5 KG and 20g")], pattern.groups)
for bad in ["(", "*a", "[z-a]", "(?P<n>a)(?P<n>b)", "a{2,1}", "\\"]:
    try:
        re.compile(bad)
    except re.error as e:
        print("error:", e)
print(re.match(r"(\d+)-(\d+)", "10-20"), len(re.findall("(a|b)*c", "ab" * 5000 + "c")))
