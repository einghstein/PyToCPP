"""A tiny key-value store with a binary log, checksums and snapshots."""
import hashlib
import io
import struct
import zlib
from dataclasses import dataclass, field
from enum import IntEnum
from typing import BinaryIO, Iterator, Optional


class Op(IntEnum):
    PUT = 1
    DELETE = 2
    CHECKPOINT = 3


class CorruptLog(Exception):
    def __init__(self, offset: int, reason: str) -> None:
        super().__init__(f"log is corrupt at {offset}: {reason}")
        self.offset = offset


@dataclass(frozen=True)
class Record:
    op: Op
    key: bytes
    value: bytes = b""

    HEADER = struct.Struct("<IBHI")

    def encode(self) -> bytes:
        body = self.key + self.value
        head = self.HEADER.pack(zlib.crc32(body), self.op, len(self.key), len(self.value))
        return head + body

    @classmethod
    def decode(cls, stream: BinaryIO) -> Optional["Record"]:
        start = stream.tell()
        head = stream.read(cls.HEADER.size)
        if not head:
            return None
        if len(head) < cls.HEADER.size:
            raise CorruptLog(start, "short header")
        crc, op, key_size, value_size = cls.HEADER.unpack(head)
        body = stream.read(key_size + value_size)
        if len(body) != key_size + value_size:
            raise CorruptLog(start, "short body")
        if zlib.crc32(body) != crc:
            raise CorruptLog(start, f"checksum {crc:#010x}")
        return cls(Op(op), body[:key_size], body[key_size:])


@dataclass
class Store:
    log: io.BytesIO = field(default_factory=io.BytesIO)
    data: dict[bytes, bytes] = field(default_factory=dict)
    writes: int = 0

    def put(self, key: str, value: str | bytes) -> None:
        raw = value.encode() if isinstance(value, str) else value
        self._append(Record(Op.PUT, key.encode(), raw))

    def delete(self, key: str) -> bool:
        if key.encode() not in self.data:
            return False
        self._append(Record(Op.DELETE, key.encode()))
        return True

    def _append(self, record: Record) -> None:
        self.log.seek(0, io.SEEK_END)
        self.log.write(record.encode())
        self.apply(record)
        self.writes += 1

    def apply(self, record: Record) -> None:
        match record.op:
            case Op.PUT:
                self.data[record.key] = record.value
            case Op.DELETE:
                del self.data[record.key]
            case _:
                pass

    def digest(self) -> str:
        h = hashlib.sha256()
        for key in sorted(self.data):
            h.update(key); h.update(b"\0"); h.update(self.data[key])
        return h.hexdigest()[:16]


def replay(raw: bytes) -> Iterator[Record]:
    stream = io.BytesIO(raw)
    while (record := Record.decode(stream)) is not None:
        yield record


def recover(raw: bytes) -> tuple[Store, Optional[CorruptLog]]:
    store = Store()
    try:
        for record in replay(raw):
            store.apply(record)
    except CorruptLog as problem:
        return store, problem
    return store, None


def main() -> None:
    store = Store()
    for i in range(20):
        store.put(f"key{i % 7}", f"value-{i}" * (i % 3 + 1))
    print(store.delete("key3"), store.delete("nothing"), store.writes, len(store.data))
    store.put("binary", bytes(range(250, 256)))
    raw = store.log.getvalue()
    print(len(raw), store.digest(), raw[:24].hex(" ", 4))
    again, problem = recover(raw)
    print(again.digest() == store.digest(), problem, again.data[b"binary"])
    print([(r.op.name, r.key.decode(), len(r.value)) for r in replay(raw)][-3:])
    for cut in (len(raw) - 3, len(raw) - 14):
        partial, problem = recover(raw[:cut])
        print(len(partial.data), problem, problem.offset if problem else None)
    broken = bytearray(raw)
    broken[40] ^= 0xFF
    partial, problem = recover(bytes(broken))
    print(sorted(partial.data), problem)
    print(Record(Op.PUT, b"k", b"v"), Record(Op.DELETE, b"k") == Record(Op.DELETE, b"k"), hash(Record(Op.PUT, b"a")) == hash(Record(Op.PUT, b"a")))


main()
