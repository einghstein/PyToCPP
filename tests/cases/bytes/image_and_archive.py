"""Binary file formats: a BMP image, a WAV sound, and a small archive with compression."""
import os
from dataclasses import dataclass
from typing import BinaryIO, Iterator

BASE = "/tmp/pytocpp_formats_%d" % os.getpid()


def u16(n: int) -> bytes:
    return n.to_bytes(2, "little")


def u32(n: int) -> bytes:
    return n.to_bytes(4, "little")


class Image:
    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.pixels = [bytearray(width * 3) for _ in range(height)]

    def __setitem__(self, xy, rgb):
        x, y = xy
        r, g, b = rgb
        self.pixels[y][3 * x:3 * x + 3] = bytes((b, g, r))

    def __bytes__(self) -> bytes:
        padding = b"\0" * (-self.width * 3 % 4)
        body = b"".join(bytes(row) + padding for row in reversed(self.pixels))
        header = b"BM" + u32(54 + len(body)) + u32(0) + u32(54)
        info = u32(40) + u32(self.width) + u32(self.height) + u16(1) + u16(24) + bytes(24)
        return header + info + body


def read_bmp(f: BinaryIO) -> tuple[int, int, list[bytes]]:
    header = f.read(54)
    if header[:2] != b"BM":
        raise ValueError(f"not a BMP: {header[:2]!r}")
    size, start = int.from_bytes(header[2:6], "little"), int.from_bytes(header[10:14], "little")
    width = int.from_bytes(header[18:22], "little")
    height = int.from_bytes(header[22:26], "little")
    f.seek(start)
    stride = (width * 3 + 3) // 4 * 4
    rows = [f.read(stride)[:width * 3] for _ in range(height)]
    assert f.tell() == size and f.read(1) == b""
    return width, height, rows[::-1]


def pack_runs(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        n = 1
        while n < 255 and i + n < len(data) and data[i + n] == data[i]:
            n += 1
        out += bytes([n, data[i]])
        i += n
    return bytes(out)


def unpack_runs(data: bytes) -> bytes:
    return b"".join(data[i + 1:i + 2] * data[i] for i in range(0, len(data), 2))


@dataclass
class Entry:
    name: str
    data: bytes

    def encode(self) -> bytes:
        name, packed = self.name.encode(), pack_runs(self.data)
        return bytes([len(name)]) + name + u32(len(packed)) + packed


class Archive:
    MAGIC = b"\x93ARC\r\n\x1a\n"

    def __init__(self) -> None:
        self.entries: dict[str, Entry] = {}

    def add(self, name: str, data: bytes) -> None:
        self.entries[name] = Entry(name, data)

    def save(self, path: str) -> int:
        with open(path, "wb") as f:
            f.write(self.MAGIC)
            for entry in self.entries.values():
                f.write(entry.encode())
            return f.tell()

    @classmethod
    def load(cls, path: str) -> "Archive":
        archive = cls()
        with open(path, "rb") as f:
            if (magic := f.read(len(cls.MAGIC))) != cls.MAGIC:
                raise ValueError(f"bad magic {magic!r}")
            while size := f.read(1):
                name = f.read(size[0]).decode()
                archive.add(name, unpack_runs(f.read(int.from_bytes(f.read(4), "little"))))
        return archive

    def __iter__(self) -> Iterator[Entry]:
        yield from self.entries.values()


image = Image(5, 3)
for x in range(5):
    image[x, x % 3] = (255, x * 40, 10)
raw = bytes(image)
print(len(raw), raw[:26].hex(" ", 2), raw[54:70])
with open(BASE + ".bmp", "wb") as out:
    print(out.write(raw))
with open(BASE + ".bmp", "rb") as f:
    w, h, rows = read_bmp(f)
    print(w, h, rows[0], rows == [bytes(r) for r in image.pixels])

samples = [int(8000 * ((i * 37 % 101) / 50 - 1)) for i in range(64)]
pcm = b"".join(s.to_bytes(2, "little", signed=True) for s in samples)
wav = b"RIFF" + u32(36 + len(pcm)) + b"WAVEfmt " + u32(16) + u16(1) + u16(1) + u32(8000) \
    + u32(16000) + u16(2) + u16(16) + b"data" + u32(len(pcm)) + pcm
chunk = wav[wav.index(b"data") + 8:]
back = [int.from_bytes(chunk[i:i + 2], "little", signed=True) for i in range(0, len(chunk), 2)]
print(len(wav), wav[:16], back == samples, min(back), max(back))

archive = Archive()
archive.add("zeros", bytes(1000))
archive.add("text \xe9", "h\xe9llo".encode() * 3)
archive.add("image", raw)
archive.add("empty", b"")
print(archive.save(BASE + ".arc"), os.path.getsize(BASE + ".arc"))
for entry in Archive.load(BASE + ".arc"):
    print(entry.name, len(entry.data), entry == archive.entries[entry.name], entry.data[:6])
try:
    Archive.load(BASE + ".bmp")
except ValueError as e:
    print(e)
try:
    with open(BASE + ".arc", "rb") as f:
        read_bmp(f)
except ValueError as e:
    print(e)
os.remove(BASE + ".bmp")
os.remove(BASE + ".arc")
