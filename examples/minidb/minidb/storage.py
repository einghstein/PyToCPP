"""The file format: a header, then one block per table with a checksum.

    header   b"MINIDB" + version (u16) + number of tables (u32)
    block    length (u32) + CRC-32 (u32) + bytes
"""
from __future__ import annotations

import struct
import zlib
from datetime import date
from pathlib import Path
from typing import BinaryIO

from .errors import CorruptFileError
from .nodes import ColumnDef
from .table import Table
from .values import ColumnType, Value

MAGIC = b"MINIDB"
VERSION = 1
HEADER = struct.Struct("<6sHI")
BLOCK = struct.Struct("<II")

NULL, FALSE, TRUE, INTEGER, REAL, TEXT, DATE = range(7)


class Writer:
    def __init__(self):
        self.data = bytearray()

    def varint(self, number: int) -> None:
        """Seven bits per byte, the lowest first; small negative numbers stay short."""
        number = number * 2 if number >= 0 else -number * 2 - 1
        while number > 0x7F:
            self.data.append(number & 0x7F | 0x80)
            number >>= 7
        self.data.append(number)

    def text(self, text: str) -> None:
        encoded = text.encode("utf-8")
        self.varint(len(encoded))
        self.data += encoded

    def value(self, value: Value) -> None:
        match value:
            case None:
                self.data.append(NULL)
            case bool():
                self.data.append(TRUE if value else FALSE)
            case int():
                self.data.append(INTEGER)
                self.varint(value)
            case float():
                self.data.append(REAL)
                self.data += struct.pack("<d", value)
            case str():
                self.data.append(TEXT)
                self.text(value)
            case date():
                self.data.append(DATE)
                self.varint(value.toordinal())


class Reader:
    def __init__(self, data: bytes):
        self.data = memoryview(data)
        self.position = 0

    def take(self, count: int) -> bytes:
        piece = self.data[self.position:self.position + count]
        if len(piece) < count:
            raise CorruptFileError("the file ends too early")
        self.position += count
        return bytes(piece)

    def byte(self) -> int:
        return self.take(1)[0]

    def varint(self) -> int:
        number = shift = 0
        while True:
            byte = self.byte()
            number |= (byte & 0x7F) << shift
            if byte < 0x80:
                return number >> 1 if number % 2 == 0 else -(number >> 1) - 1
            shift += 7

    def text(self) -> str:
        return self.take(self.varint()).decode("utf-8")

    def value(self) -> Value:
        kind = self.byte()
        if kind == NULL:
            return None
        if kind in (FALSE, TRUE):
            return kind == TRUE
        if kind == INTEGER:
            return self.varint()
        if kind == REAL:
            return struct.unpack("<d", self.take(8))[0]
        if kind == TEXT:
            return self.text()
        if kind == DATE:
            return date.fromordinal(self.varint())
        raise CorruptFileError(f"unknown kind of value: {kind}")


def pack_table(table: Table) -> bytes:
    out = Writer()
    out.text(table.name)
    out.varint(len(table.columns))
    for column in table.columns:
        out.text(column.name)
        out.data.append(column.type.value)
        out.data.append(column.not_null | column.unique << 1 | column.primary_key << 2)
        out.value(column.default)
    named = [index for index in table.indexes.values() if not index.name.endswith("_key")]
    out.varint(len(named))
    for index in named:
        out.text(index.name)
        out.varint(index.column)
        out.varint(int(index.unique))
    out.varint(table.next_number)
    out.varint(len(table))
    for number, row in table.scan():
        out.varint(number)
        for value in row:
            out.value(value)
    return bytes(out.data)


def unpack_table(data: bytes) -> Table:
    source = Reader(data)
    name = source.text()
    columns = []
    for _ in range(source.varint()):
        column_name = source.text()
        kind = ColumnType(source.byte())
        flags = source.byte()
        columns.append(ColumnDef(column_name, kind, not_null=bool(flags & 1), unique=bool(flags & 2),
                                 primary_key=bool(flags & 4), default=source.value()))
    table = Table(name, columns)
    for _ in range(source.varint()):
        index_name = source.text()
        position = source.varint()
        table.create_index(index_name, columns[position].name, bool(source.varint()))
    next_number = source.varint()
    for _ in range(source.varint()):
        number = source.varint()
        table.put(number, tuple(source.value() for _ in columns))
    table.next_number = next_number
    return table


def save(tables: dict[str, Table], path: str | Path) -> int:
    """Write everything to ``path`` and return the size of the file."""
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    with open(temporary, "wb") as file:
        file.write(HEADER.pack(MAGIC, VERSION, len(tables)))
        for table in tables.values():
            block = pack_table(table)
            file.write(BLOCK.pack(len(block), zlib.crc32(block)))
            file.write(block)
        size = file.tell()
    temporary.replace(path)
    return size


def _read_exactly(file: BinaryIO, count: int) -> bytes:
    data = file.read(count)
    if len(data) != count:
        raise CorruptFileError("the file ends too early")
    return data


def load(path: str | Path) -> dict[str, Table]:
    tables = {}
    with open(path, "rb") as file:
        magic, version, count = HEADER.unpack(_read_exactly(file, HEADER.size))
        if magic != MAGIC:
            raise CorruptFileError("this is not a minidb file")
        if version > VERSION:
            raise CorruptFileError(f"version {version} is too new")
        for _ in range(count):
            length, checksum = BLOCK.unpack(_read_exactly(file, BLOCK.size))
            block = _read_exactly(file, length)
            if zlib.crc32(block) != checksum:
                raise CorruptFileError("wrong checksum")
            table = unpack_table(block)
            tables[table.name] = table
    return tables
