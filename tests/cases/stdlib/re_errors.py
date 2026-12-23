import re

bad = ["(abc", "abc)", "*a", "a**", "[abc", "[z-a]", r"\q", "a\\", "(?P<1>x)", "(?P<n>a)(?P<n>b)",
       r"(a)\2", "(?<=a+)b", "a{3,2}", "(?P=nope)", "(?z)", "x(?i)", "line\n(oops"]
for pattern in bad:
    try:
        re.compile(pattern)
        print("compiled", repr(pattern))
    except re.error as e:
        print(e)

try:
    re.search("(", "x")
except re.PatternError as e:
    print(e.msg, e.pos, e.pattern, e.lineno, e.colno)
try:
    re.sub("(a)", r"\2", "a")
except re.error as e:
    print(e)
m = re.search("a", "a")
if m:
    try:
        m.group(1)
    except IndexError as e:
        print("IndexError:", e)
    try:
        m.group("x")
    except IndexError as e:
        print("IndexError:", e)
nothing = re.search("z", "abc")
print(nothing is None)
re.purge()
re.compile("a(")
