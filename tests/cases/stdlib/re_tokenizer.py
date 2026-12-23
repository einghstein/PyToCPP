import re

TOKEN = re.compile(r"""
    (?P<number> \d+ (?: \. \d* )? )   # integer or decimal
  | (?P<name>   [A-Za-z_]\w* )
  | (?P<op>     \*\* | [-+*/=()] )
  | (?P<space>  \s+ )
  | (?P<bad>    . )
""", re.VERBOSE)


def tokenize(text: str) -> list[tuple[str, str]]:
    out = []
    for m in TOKEN.finditer(text):
        kind = m.lastgroup
        if kind != "space":
            out.append((kind, m.group()))
    return out


def walk(text: str) -> None:
    pos = 0
    word = re.compile(r"\s*(\w+|\S)")
    while True:
        m = word.match(text, pos)
        if m is None:
            break
        print(m.group(1), m.span(1), m.start(), m.end(), m.lastindex)
        pos = m.end()


for kind, value in tokenize("x = 3.14 * (y ** 2) - _z1 ?"):
    print(kind, repr(value))
walk("alpha + beta*10 ;")
print(TOKEN.groups, TOKEN.groupindex["op"])
long = "ab " * 20000
print(len(tokenize(long)), len(re.findall(r"(a|b| )*", long)))
