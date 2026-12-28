"""Classes based on str: text that carries attributes and methods of its own."""
import json
import re
from typing import Any, Optional


class Name(str):
    prefix: Optional[str]

    def __new__(cls, prefix: Optional[str], name: str) -> "Name":
        if not prefix:
            obj = str.__new__(cls, name)
        else:
            obj = str.__new__(cls, prefix + ":" + name)
        obj.prefix = prefix
        return obj


class Node:
    parent = None

    def setup(self, parent=None):
        self.parent = parent

    def depth(self):
        return 0 if self.parent is None else 1


class Text(str, Node):
    MARK = ""

    def __new__(cls, value):
        if isinstance(value, str):
            u = str.__new__(cls, value)
        else:
            u = str.__new__(cls, value, "utf-8")
        u.setup()
        return u

    def __getitem__(self, key):
        if isinstance(key, str):
            raise TypeError("no text here")
        return super(Text, self).__getitem__(key)

    def shown(self):
        return self.MARK + self + self.MARK


class Comment(Text):
    MARK = "--"


class Loud(str):
    def upper(self):
        return "<" + super().upper() + ">"

    def __str__(self):
        return "loud " + str.__str__(self)

    def __repr__(self):
        return f"Loud({super().__repr__()})"


class Bare(str):
    pass


def keep(x: str) -> str:
    return x


def describe(x: Any) -> str:
    return f"{type(x).__name__}:{isinstance(x, str)}:{isinstance(x, Node)}:{x!r}"


n = Name("xml", "lang")
print(n, repr(n), n.prefix, len(n), n == "xml:lang", "xml:lang" == n, n + "!", "?" + n, n.upper(), n[0], n[1:3], n in ["xml:lang"])
print({"xml:lang": 1}[n], {n: 2}["xml:lang"], hash(n) == hash("xml:lang"), "ml" in n, n.split(":"), sorted([n, "abc", "zz"]), n < "y", bool(Name("", "")))
print(f"{n}|{n:>10}|{n!r}", "%s %r" % (n, n), "{}".format(n), "-".join([n, "b"]), re.sub("l", "L", n), json.dumps({n: n}), "a xml:lang b".replace(n, "_"))
t, c = Text("some text"), Comment(b"caf\xc3\xa9")
print(describe(t), describe(c), describe("plain"), describe(3))
print(t.shown(), c.shown(), t.depth(), c[0], c[-2:], [x for x in c], t.parent)
c.setup(t)
print(c.depth(), c.parent is t, c is c, c == Comment("café"), c is Comment("café"), c != "x")
try:
    t["a"]
except TypeError as e:
    print("error", e)
k = keep(c)
print(type(k).__name__, k is c, isinstance(k, Comment), type(k.strip()).__name__, type(k + "").__name__, type(str(k)).__name__)
loud = Loud("hey")
print(loud, repr(loud), loud.upper(), loud.lower(), [loud], "say " + loud, len(loud), f"{loud}")
b = Bare(12)
print(b, b.isdigit(), int(b), Bare() == "", type(b).__name__, isinstance(b, Bare), float(Bare("2.5")))
mixed = [t, "x", c, n, b]
print([type(x).__name__ for x in mixed], "".join(mixed), max(mixed), [x.upper() for x in mixed], {x: len(x) for x in mixed})
for x in mixed:
    match x:
        case Comment(): print("comment")
        case str(s): print("str", s)
