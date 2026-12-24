import struct
from struct import Struct, pack, unpack, calcsize
HEADER = "<4sHI"
ENTRY = Struct(">hh")
class Packet:
    FORMAT = "!BBH"
    SIZE = struct.calcsize(FORMAT)
    def __init__(self, kind, flags, length):
        self.kind, self.flags, self.length = kind, flags, length
    def to_bytes(self) -> bytes:
        return struct.pack(self.FORMAT, self.kind, self.flags, self.length)
    @classmethod
    def from_bytes(cls, data: bytes) -> "Packet":
        kind, flags, length = struct.unpack(cls.FORMAT, data[:cls.SIZE])
        return cls(kind, flags, length)
    def __repr__(self): return f"Packet({self.kind}, {self.flags}, {self.length})"
p = Packet(1, 255, 65535); raw = p.to_bytes(); print(raw, Packet.SIZE, Packet.from_bytes(raw + b"zz"))
data = struct.pack(HEADER, b"RIFF", 7, 1 << 31); print(data, len(data), calcsize(HEADER))
magic, version, size = struct.unpack(HEADER, data); print(magic.decode(), version + 1, size * 2)
print(unpack("<h", b"\xff\xff")[0] - 1, unpack("<H", b"\xff\xff"))
(x,) = struct.unpack("<d", struct.pack("<d", 3.25)); print(x / 2)
print(ENTRY.pack(-1, 2), ENTRY.unpack(b"\0\1\xff\xfe"), ENTRY.size, ENTRY.format, ENTRY)
samples = [0, 100, -100, 32767, -32768]
packed = struct.pack(f"<{len(samples)}h", *samples); print(packed)
back = struct.unpack("<%dh" % len(samples), packed); print(back, sum(back))
back = struct.unpack("<" + "h" * len(samples), packed); print(list(back), max(back))
print(struct.unpack("5s3p?x", b"abcde\x02hi\x01\0"), pack("6p", b"hello world"), pack("3s", b"abcdef"), pack("?c", [], b"x"))
for a, b in struct.iter_unpack("<BH", bytes(range(9))): print(a, b, end=";")
print()
for e in ENTRY.iter_unpack(bytes(8)): print(e, end=" ")
print()
buf = bytearray(10); struct.pack_into("<I", buf, 2, 0xDEADBEEF); print(buf, struct.unpack_from("<I", buf, 2)); struct.pack_into(">H", buf, -2, *[513]); print(buf, struct.unpack_from(">H", buf, -2), struct.unpack_from("B", buf))
print(struct.pack("bhilq?fd3sc", 1, 2, 3, 4, 5, True, 1.5, 2.5, b"ab", b"c"), calcsize("bhilq?fd3sc"), calcsize("=bhilq?fd3sc"), calcsize("ii 3h  2x"), calcsize("bq0q"), calcsize("b0q"))
for v in (0.0, -0.0, 1.0, 65504.0, 1/3, 5.960464477539063e-08, 2.9e-8, 3e-8, 6.1e-5, float("inf"), float("-inf"), float("nan"), 0.1, -2.5, 1023.5, 1024.5, 2049.0, 2051.0):
    h = struct.pack("<e", v); f = struct.pack(">f", v); print(h, struct.unpack("<e", h)[0], f, struct.unpack(">f", f)[0])
def attempt(fmt, *args):
    try:
        print(fmt, struct.pack(fmt, *args))
    except (struct.error, OverflowError, TypeError) as e:
        print(fmt, type(e).__name__, e)
for fmt, args in [("<h",(40000,)),("<h",("a",)),("<h",(1.5,)),("<B",(256,)),("<B",(-1,)),("i",(2**40,)),("Q",(-1,)),("<I",(-1,)),("I",(4294967295,)),("c",(b"ab",)),("c",("a",)),("3s",("abc",)),("5p",(1,)),("f",("x",)),("f",(1e300,)),("e",(1e10,)),("e",(65519.99,)),("e",(65520.0,)),("<f",(1e300,)),("<hh",(1,)),("<h",(1,2)),("z",(1,)),("3",(1,)),("<P",(1,)),("P",(5,)),("P",(-1,)),("n",(1,)),("<n",(1,)),("?",("x",)),("b",(200,)),("<b",(-129,)),("H",(-1,)),("<H",(65536,)),("99999999999999999999s",(b"",)),("",(1,)),("b",(None,)),("c",(1,)),("d",(b"",)),("d",(3,)),("d",(True,)),("x",(1,)),("h",(True,)),("2 h",(1,2)),("0s",(b"abc",)),("0h",()),(" < h",(1,)), ("c",(bytearray(b"x"),)), ("2s", (bytearray(b"xyz"),))]:
    attempt(fmt, *args)
def tryit(f):
    try: print(f())
    except Exception as e: print(type(e).__name__, e)
tryit(lambda: struct.unpack("<h", b"a")); tryit(lambda: struct.unpack("", b"a")); tryit(lambda: struct.unpack("", b""))
tryit(lambda: struct.unpack_from("<h", b"abc", 2)); tryit(lambda: struct.unpack_from("<h", b"abc", -5)); tryit(lambda: struct.unpack_from("<i", b"abc", -2)); tryit(lambda: struct.unpack_from("<i", b"abcd", 9))
b = bytearray(4)
tryit(lambda: struct.pack_into("<i", b, 2, 7)); tryit(lambda: struct.pack_into("<i", b, -2, 7)); tryit(lambda: struct.pack_into("<i", b, -9, 7)); tryit(lambda: struct.pack_into("<i", b, 0)); tryit(lambda: struct.pack_into("<i", b"abcd", 0, 7)); tryit(lambda: struct.pack_into("<i", b, 0, -7)); print(b)
tryit(lambda: struct.pack_into("<HB", b, 0, 1, 999)); print(b)
tryit(lambda: list(struct.iter_unpack("<h", b"abc"))); tryit(lambda: struct.iter_unpack("", b"abc"))
tryit(lambda: ENTRY.pack(1)); tryit(lambda: ENTRY.unpack(b"")); tryit(lambda: struct.Struct("!!"))
def fmt_of(n): return "<" + {1: "B", 2: "H", 4: "I"}[n]
for n in (1, 2, 4): print(struct.unpack(fmt_of(n), b"\x01\x02\x03\x04"[:n]))
order = "big"; print(unpack("<I" if order == "little" else ">I", b"\0\0\1\0")[0] + 1)
readers = {"point": Struct("<ff"), "count": Struct("<H")}
for name, s in readers.items(): print(name, s.unpack(bytes(s.size)))
