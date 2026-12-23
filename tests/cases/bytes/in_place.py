"""bytearray: changing it in place; bytes in loops, classes, patterns and containers."""
from typing import Any
import copy
def show(*xs):
    print(*xs)
ba = bytearray(b"hello world")
alias = ba
ba += b"!"
show(alias, alias is ba)
ba[0] = ord("J")
ba[1] ^= 0x20
ba[-1] += 1
show(ba)
ba[2:4] = b"LLL"
show(ba)
ba[::2] = bytes(len(ba[::2]))
show(ba)
del ba[0]
del ba[0:3]
del ba[::2]
show(ba, len(ba))
ba[:] = b"0123456789"
del ba[8:2:-2]
show(ba)
ba.extend([65, 66])
ba.extend(b"CD")
ba.extend(range(3))
ba.extend(ba)
show(ba)
ba.insert(0, 1); ba.insert(100, 2); ba.insert(-1, 3)
show(ba, ba.pop(), ba.pop(0), ba)
ba.remove(65)
ba.reverse()
show(ba)
c = ba.copy()
ba.clear()
show(ba, c, not ba)
ba *= 3
c *= 2
show(ba, c)
d = copy.copy(c); e = copy.deepcopy(c)
d.append(1); e[0] = 0
show(c, d, e)
b = b"abc"
keep = b
b += b"def"
b += bytearray(b"!")
show(b, keep)
b *= 2
show(b)
for i, x in enumerate(b"xyz"):
    show(i, x)
first, *rest = b"abcd"
show(first, rest)
x, y = b"ab"
show(x, y)
cmd = b"GET /index HTTP/1.1"
match cmd.split():
    case [b"GET", path, _]:
        show("get", path)
    case _:
        show("other")
match b:
    case b"abcdef!abcdef!":
        show("matched")
    case _:
        show("no")
def kind(v: Any) -> str:
    if isinstance(v, bytes):
        return "bytes " + v.decode() + str(v[0])
    if isinstance(v, bytearray):
        v.append(33)
        return "bytearray " + v.hex()
    if isinstance(v, str):
        return "str " + v
    return "other " + repr(v)
for item in [b"abc", bytearray(b"x"), "s", 5, None]:
    show(kind(item))
def total(data: bytes) -> int:
    t = 0
    for byte in data:
        t = (t + byte) & 0xFF
    return t
show(total(b"hello"), total(bytearray(b"hello")))
def opt(data: bytes | None = None, sep: bytes = b"--") -> bytes:
    if data is None:
        return sep
    return data + sep
show(opt(), opt(b"x"), opt(b"x", b"y"))
table = {}
for word in b"the cat the dog".split():
    table[word] = table.get(word, 0) + 1
show(table)
class Packet:
    MAGIC = b"\x89P"
    def __init__(self, body: bytes):
        self.body = body
        self.buf = bytearray()
    def write(self) -> bytes:
        self.buf += self.MAGIC
        self.buf += len(self.body).to_bytes(2, "big")
        self.buf += self.body
        self.buf[0] = 1
        return bytes(self.buf)
p = Packet(b"data")
show(p.write(), p.buf)
nested = [bytearray(2) for _ in range(2)]
nested[0][1] = 7
nested[1][0] += 9
show(nested)
pair = (b"a", bytearray(b"b"))
show(pair, pair == (b"a", b"b"))
fs = [bytes, bytearray]
show([f([1, 2]) for f in fs], list(map(bytes, [[1], [2, 3]])))
show(list(map(bytes.upper, [b"a", b"b"])), sorted([b"Bb", b"a"], key=bytes.lower))
show(max(b"abc", b"abd"), b"a" in b"abc", 97 in b"abc", b"q" not in b"abc")
t1, t2 = b"k=v".split(b"=")
show(t1, t2, t1 + t2)
u = b"abc"
u = u[1:]
while u:
    show(u)
    u = u[1:]
print(b"abc", bytearray(b"q"), sep="|", end=b"!\n".decode())
s: set[bytes] = set()
s.add(b"z"); s.add(b"z")
show(s, frozenset([b"a"]))
assert b"abc"[0:2] == b"ab", "slice"
show({**{b"k": 1}}, [*b"ab"], (*b"cd",))
bytearray(b"abc")[5] = 1
