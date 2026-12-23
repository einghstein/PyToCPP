"""A framed protocol: a parser fed with pieces, messages as classes, bytes as dict keys."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Kind(Enum):
    HELLO = 1
    DATA = 2
    BYE = 3


class ProtocolError(Exception):
    def __init__(self, message: str, raw: bytes):
        super().__init__(f"{message}: {raw!r}")
        self.raw = raw


@dataclass(frozen=True)
class Message:
    kind: Kind
    payload: bytes = b""
    tags: tuple[bytes, ...] = ()

    def encode(self) -> bytes:
        body = b"\x1f".join((self.payload, *self.tags))
        head = b"\xaa" + self.kind.value.to_bytes() + len(body).to_bytes(2)
        return head + body + bytes([sum(head + body) & 0xFF])


@dataclass
class Parser:
    buffer: bytearray = field(default_factory=bytearray)
    dropped: bytes = b""

    def feed(self, data: bytes) -> list[Message]:
        self.buffer += data
        found = []
        while (message := self.next()) is not None:
            found.append(message)
        return found

    def next(self) -> Optional[Message]:
        start = self.buffer.find(0xAA)
        if start < 0:
            self.dropped += self.buffer
            self.buffer.clear()
            return None
        self.dropped += self.buffer[:start]
        del self.buffer[:start]
        if len(self.buffer) < 4:
            return None
        size = int.from_bytes(self.buffer[2:4])
        if len(self.buffer) < size + 5:
            return None
        frame = bytes(self.buffer[:size + 5])
        del self.buffer[:size + 5]
        if sum(frame[:-1]) & 0xFF != frame[-1]:
            raise ProtocolError("bad checksum", frame)
        payload, *tags = frame[4:-1].split(b"\x1f")
        return Message(Kind(frame[1]), payload, tuple(tags))


messages = [Message(Kind.HELLO, b"me"), Message(Kind.DATA, bytes(range(5)), (b"a", b"\xffb")),
            Message(Kind.DATA, "\u20ac5".encode()), Message(Kind.BYE)]
stream = b"noise" + b"".join(m.encode() for m in messages) + b"\xaa\x02"
print(stream)
for step in (1, 7, 1000):
    parser = Parser()
    got = [m for i in range(0, len(stream), step) for m in parser.feed(stream[i:i + step])]
    print(step, got == messages, parser)
for m in got:
    print(m)
broken = bytearray(messages[1].encode())
broken[5] ^= 0x10
try:
    Parser().feed(bytes(broken))
except ProtocolError as e:
    print(e, len(e.raw))
try:
    Parser().feed(b"\xaa\x09\x00\x00\xb3")
except ValueError as e:
    print(e)

request = b"GET /a%20b?x=1&y=%41 HTTP/1.1\r\nHost: example\r\nAccept: */*\r\nHost: two\r\n\r\nbody"
head, _, body = request.partition(b"\r\n\r\n")
first, *lines = head.split(b"\r\n")
method, target, version = first.split()
headers: defaultdict[bytes, list[bytes]] = defaultdict(list)
for line in lines:
    key, value = line.split(b":", 1)
    headers[key.strip().lower()].append(value.strip())
print(method, target, version, dict(headers), body)


def unquote(raw: bytes) -> str:
    first, *rest = raw.split(b"%")
    return (first + b"".join(bytes.fromhex(p[:2].decode()) + p[2:] for p in rest)).decode()


path, _, query = target.partition(b"?")
print(unquote(path), {k.decode(): unquote(v) for k, v in (p.split(b"=") for p in query.split(b"&"))})
match method:
    case b"GET" | b"HEAD":
        print("read only")
    case _:
        print("other")
print(Counter(b"abracadabra").most_common(3), Counter([b"a", b"b", b"a"])[b"a"])
queue = deque([b"one", b"two"])
queue.append(b"three")
queue.rotate(1)
print(queue, queue.popleft() + b"!", b"two" in queue)
print({b"k": [b"v"]}, {b"s"}, (b"t",), [None, b"", bytearray()])
print(sorted({b"b": 1, b"a": 2, b"B": 3}.items()), min([b"b", b"ab"], key=len))
