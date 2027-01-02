"""zlib: compressing and unpacking, whole and in pieces."""
import zlib


def show(name, f):
    try:
        print(name, f())
    except (zlib.error, ValueError, TypeError) as e:
        print(name, type(e).__name__, type(e).__module__, e)


text = b"the quick brown fox jumps over the lazy dog, " * 60
noise = bytes((i * i * 7 + i // 3) % 256 for i in range(50000))
for data in (b"", b"a", text, noise, bytearray(text)):
    for level in (-1, 0, 1, 6, 9):
        packed = zlib.compress(data, level)
        print(len(data), level, len(packed), zlib.crc32(packed), zlib.decompress(packed) == data)
print(zlib.compress(b"hello hello hello"), zlib.compress(b"hello", wbits=-15), zlib.compress(b"hello", 9, wbits=31))
print(zlib.decompress(zlib.compress(b"raw", wbits=-15), wbits=-15), zlib.decompress(zlib.compress(b"gz", wbits=31), 47))
million = zlib.compress(bytes(3_000_000))
print(len(million), len(zlib.decompress(million)))

show("no header", lambda: zlib.decompress(b"abc"))
show("cut off", lambda: zlib.decompress(zlib.compress(text)[:-3]))
show("empty", lambda: zlib.decompress(b""))
damaged = bytearray(zlib.compress(text))
damaged[-1] ^= 1
show("checksum", lambda: zlib.decompress(damaged))
show("level", lambda: zlib.compress(b"", 11))
show("level", lambda: zlib.compressobj(11))
show("wbits", lambda: zlib.decompressobj(99))
show("extra", lambda: zlib.decompress(zlib.compress(b"abc") + b"xyz"))

c = zlib.compressobj(9)
parts = [c.compress(text[i:i + 100]) for i in range(0, len(text), 100)]
middle = c.flush(zlib.Z_SYNC_FLUSH)
parts += [middle, c.compress(noise), c.flush()]
packed = b"".join(parts)
print(len(packed), zlib.crc32(packed), middle[-4:], zlib.decompress(packed) == text + noise)
show("after flush", lambda: c.compress(b"x"))

d = zlib.decompressobj()
out = b""
for i in range(0, len(packed), 37):
    out += d.decompress(packed[i:i + 37])
print(out == text + noise, d.eof, d.unused_data, d.flush())
d = zlib.decompressobj()
first = d.decompress(packed + b"more", 10)
print(first, d.eof, len(d.unconsumed_tail) > 0, d.unused_data)
pieces = [first]
while not d.eof:
    piece = d.decompress(d.unconsumed_tail, 1000)
    assert len(piece) <= 1000
    pieces.append(piece)
print(b"".join(pieces) == text + noise, d.unused_data, d.unconsumed_tail)
d.decompress(b"!")
print(d.unused_data)
d = zlib.decompressobj()
begun = d.decompress(packed, 5)
print(begun + d.flush() == text + noise)
show("negative", lambda: zlib.decompressobj().decompress(b"", -1))
print(zlib.MAX_WBITS, zlib.DEFLATED, zlib.Z_BEST_COMPRESSION, zlib.Z_FINISH)

small = zlib.compress(b"hello" * 50)
for limit in (0, 1000, 10):
    d = zlib.decompressobj()
    d.decompress(small + b"more", limit)
    print(limit, d.eof, d.unused_data, d.unconsumed_tail[-4:])
    d.decompress(d.unconsumed_tail)
    print(d.eof, d.unused_data, d.unconsumed_tail)
    d.decompress(b"zz")
    print(d.unused_data, d.unconsumed_tail, d.flush(), d.unused_data)
