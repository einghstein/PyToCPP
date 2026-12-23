import re

print(re.findall(r"abc", "ABC abc Abc", re.I))
print(re.findall(r"(?i)straße|é+", "STRAẞE Straße ÉÉ"))
print(re.findall(r"^\w+$", "one\ntwo\nthree", re.M | re.I))
print(re.search(r"a.b", "a\nb"), re.search(r"a.b", "a\nb", re.DOTALL))
print(re.findall(r"\w+", "héllo wörld ٣٤"), re.findall(r"\w+", "héllo wörld", re.ASCII))
print(re.findall(r"(?i:ab)c", "ABc abC"))
m = re.match(r"(?P<first>\w+)(?: (?P<middle>\w+))? (?P<last>\w+)", "Ada Lovelace")
if m is not None:
    print(m.group("first"), m.group("middle"), m.group(3))
    print(m.groups(), m.groups("-"))
    print(m.groupdict("?"))
    print(m.span("middle"), m.start(2), m[0])
    a, b, c = m.group(1, 2, 3)
    print(a, b, c, b is None)
    print(m)
p = re.compile(r"(\d+)-(\d+)", re.IGNORECASE | re.MULTILINE)
print(p)
print(p.pattern, p.groups, p.flags)
print(p.findall("1-2 33-44", 2), p.search("1-2 33-44", 0, 2))
print(re.compile(p) is p)
for q in [r"(\w)\1", r"(?P<d>\d)(?P=d)", r"(?<=\$)\d+", r"(?<!\$)\b\d+", r"\w+(?=!)", r"(?>a+)b", r"a++b", r"(<)?\w+(?(1)>|!)"]:
    print(q, [x.group() for x in re.finditer(q, "aab 11 $42 7 wow! <tag> hi!")])

found: list[re.Match] = []
for line in ["a=1", "nope", "b=2"]:
    if hit := re.match(r"(\w)=(\d)", line):
        found.append(hit)
print(found)
print({h[1]: int(h[2]) for h in found})
mixed = [p, found[0], "text", None]
print(mixed)
print(re.compile("a", re.A | re.S), [re.compile(r"x+")])
