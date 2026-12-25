"""memoryview: reading, slices, writing through to a bytearray."""
import hashlib
import io
import struct
import zlib


class Reader:
    def __init__(self, data: bytes) -> None:
        self.data = memoryview(data)
        self.at = 0

    def take(self, n: int) -> memoryview:
        if self.at + n > len(self.data):
            raise EOFError(f"wanted {n} bytes at {self.at}")
        part = self.data[self.at:self.at + n]
        self.at += n
        return part

    def number(self) -> int:
        return int.from_bytes(self.take(4), "little")

    def text(self) -> str:
        return bytes(self.take(self.number())).decode("utf-8")


blob = struct.pack("<I5sI", 5, b"hello", 77)
r = Reader(blob)
print(r.text(), r.number(), len(r.data), r.at)
try:
    r.take(1)
except EOFError as e:
    print("EOFError:", e)

data = b"The quick brown fox"
view = memoryview(data)
print(len(view), view[0], view[-1], view[4:9].tobytes(), bytes(view[::-1]), view[4:9] == b"quick", view == data, view != data)
print(list(view[:3]), view[:3].tolist(), view[4:6].hex(), view[4:7].hex("-"), [chr(c) for c in view[10:15]])
print(view.nbytes, view.itemsize, view.ndim, view.format, view.readonly, view.obj == data, view.contiguous, view[::2].contiguous)
print(zlib.crc32(view) == zlib.crc32(data), hashlib.sha256(view[4:]).hexdigest() == hashlib.sha256(data[4:]).hexdigest())
print(struct.unpack_from("<H", view, 4), struct.unpack("<HH", view[4:8]))
print(b"-".join([view[:3], view[4:9]]), b"x" + view[:3], bytearray(view[:3]), str(view[:3], "ascii"), 84 in view, 1 in view)
print(view[4:9][1:3].tobytes(), memoryview(view[4:9])[::2].tobytes(), view[100:].tobytes(), bool(view), bool(view[5:5]))
print(isinstance(view, memoryview), type(view).__name__, isinstance(view, bytes), hash(view) == hash(data))
a, b, *rest = view[:5]
print(a, b, rest, sum(view[:4]), max(view), sorted(view[:4]), dict(enumerate(view[:2])))
for bad in (lambda: view[50], lambda: memoryview("text"), lambda: memoryview(5)):
    try:
        print(bad())
    except (IndexError, TypeError) as e:
        print(type(e).__name__, e)
try:
    view[0] = 1
except TypeError as e:
    print("TypeError:", e)

for wrong in (lambda: zlib.crc32(view[::2]), lambda: struct.unpack("<H", view[:4:2])):
    try:
        print(wrong())
    except (BufferError, TypeError) as e:
        print(type(e).__name__)

# writing
buffer = bytearray(b"0123456789")
with memoryview(buffer) as w:
    w[0] = 65
    w[2:4] = b"xy"
    w[::5] = bytes([66, 67])
    part = w[6:]
    part[0] = ord("!")
    print(buffer, w.readonly, part.tobytes())
    try:
        buffer.append(1)
    except BufferError as e:
        print("BufferError:", e)
    try:
        w[0] = 300
    except ValueError as e:
        print("ValueError:", e)
    try:
        w[0:2] = b"abc"
    except ValueError as e:
        print("ValueError:", e)
    buffer[1] = 90
    print(w[1], w.tobytes())
    part.release()
buffer.append(33)
print(buffer)
try:
    print(len(w))
except ValueError as e:
    print("ValueError:", e)

# reading into a part of a buffer
target = bytearray(8)
source = io.BytesIO(b"abcdef")
n = source.readinto(memoryview(target)[2:5])
print(n, target)
struct.pack_into("<H", memoryview(target)[6:], 0, 0x4142)
print(target)
total = 0
big = memoryview(bytes(range(256)) * 40)
for start in range(0, len(big), 1000):
    chunk = big[start:start + 1000]
    total += sum(chunk) + len(chunk)
print(total)


def describe(x) -> str:
    if isinstance(x, memoryview):
        return f"view of {len(x)}"
    if isinstance(x, (bytes, bytearray)):
        return f"bytes {x!r}"
    return "other"


things = [view, b"a", bytearray(b"b"), 3, view[:2]]
print([describe(t) for t in things])
anything = things[0]
print(anything[4:9].tobytes(), anything[0], len(anything), anything == data, list(anything[:2]), anything.nbytes, bytes(anything[:3]))
