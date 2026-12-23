"""bytes in classes, builtins, unpacking, formatting and slices, all in one program."""
import sys
class A:
    def __init__(self, data: bytes = b"") -> None:
        self.data = data
        self.parts: dict[bytes, int] = {}
    def add(self, b):
        self.data += b
        self.parts[bytes(b)] = self.parts.get(bytes(b), 0) + 1
        return self
    def __bytes__(self):
        return self.data
    def __len__(self):
        return len(self.data)
a = A().add(b"xy").add(bytearray(b"z")).add(b"xy")
print(bytes(a), len(a), a.parts, b"%b" % a)
def opt(n: int) -> bytes | None:
    return bytes(n) if n else None
print(opt(0), opt(2), opt(0) is None, [opt(i) for i in range(2)])
x = opt(0) or b"default"
print(x, f"{x!r:>12}|{x[0]:02x}|{x.hex():^20}|")
print(b"a" in b"cat", 97 in b"cat", b"" == "", b"a" == bytearray(b"a"), b"a" < b"b", max(b"abc", b"abd"))
print(*b"abc", sep=",")
first, *rest = b"hello"
print(first, rest, sum(b"\x01\x02"), sorted(b"hello"), list(reversed(b"abc")), set(b"aab") == {97, 98})
print(dict(zip(b"ab", [b"1", b"2"])), any(b"\0"), all(b"\x01\x02"), list(map(chr, b"hi")), bytes(map(ord, "hi")))
print([b[::-1] for b in (b"abc", b"xyz")], tuple(b"ab"), list(enumerate(b"ab", 1)))
def show(*args: bytes, **kw: bytes):
    print(args, kw, repr(b'q"\''), str(b"s"))
show(b"1", b"2", k=b"3")
print(type(b"").__name__, type(bytearray()).__name__, isinstance(b"", (bytes, str)), callable(bytes))
b = bytearray(b"hello world")
b[0:5] = b"HOWDY!"
b[-1] = 33
del b[::2]
b.insert(0, 255); b.extend([1, 2]); b.reverse()
print(b, b.pop(), b.index(33), b.copy() is b)
try:
    b[0] = 256
except ValueError as e:
    print(e)
try:
    print(b"abc"[7])
except IndexError as e:
    print(e)
print(b"%05d|%-6s|%x|%c|%a" % (42, b"ab", 255, 65, "\xe9"), b"a,b,,c".split(b","), b"-".join([b"a", b"b"]))
print("naïve €".encode("utf-16-le").hex(" ", 2), b"\xff\xfe\xac\x20".decode("utf-16"))
print("%s %r" % (b"x", b"y"), "{} {!r}".format(b"x", b"y"), hash(b"") == hash(""))
sys.exit(b"bye" == b"")
