"""gzip: compress(), decompress(), open() and GzipFile.

A file is read and unpacked at the first read(), so a fault in it shows there, and not after the part before it.
"""
from __future__ import annotations

import builtins
import io
import os
import struct
import time
import zlib
from pathlib import Path
from typing import Any, Iterator, Optional

READ, WRITE = "rb", "wb"


class BadGzipFile(OSError):
    """Exception raised in some cases for invalid gzip files."""


def compress(data: bytes, compresslevel: int = 9, *, mtime: Optional[float] = None) -> bytes:
    packed = zlib.compress(data, compresslevel, 31)
    when = time.time() if mtime is None else mtime
    return packed[:4] + struct.pack("<L", int(when)) + packed[8:9] + b"\xff" + packed[10:]


def _skip_header(data: bytes) -> int:
    """Where the packed data starts."""
    if data[:2] != b"\x1f\x8b":
        raise BadGzipFile(f"Not a gzipped file ({data[:2]!r})")
    if len(data) < 10:
        raise _ended()
    if data[2] != 8:
        raise BadGzipFile("Unknown compression method")
    flags = data[3]
    at = 10
    if flags & 4:
        if len(data) < at + 2:
            raise _ended()
        at += 2 + data[at] + 256 * data[at + 1]
    for bit in (8, 16):
        if flags & bit:
            end = data.find(b"\0", at)
            at = len(data) if end < 0 else end + 1
    if flags & 2:
        at += 2
    if at > len(data):
        raise _ended()
    return at


def _ended() -> EOFError:
    return EOFError("Compressed file ended before the end-of-stream marker was reached")


def decompress(data: bytes) -> bytes:
    data = bytes(data)
    parts: list[bytes] = []
    while data:
        d = zlib.decompressobj(-15)
        part = d.decompress(data[_skip_header(data):])
        rest = d.unused_data
        if not d.eof or len(rest) < 8:
            raise _ended()
        if int.from_bytes(rest[:4], "little") != zlib.crc32(part):
            raise BadGzipFile("CRC check failed")
        if int.from_bytes(rest[4:8], "little") != len(part) & 0xFFFFFFFF:
            raise BadGzipFile("Incorrect length of data produced")
        parts.append(part)
        data = rest[8:].lstrip(b"\0")
    return b"".join(parts)


class GzipFile:
    """A gzip file that is read or written as bytes."""

    def __init__(self, filename: Any = None, mode: Optional[str] = None, compresslevel: int = 9, fileobj: Any = None,
                 mtime: Optional[float] = None) -> None:
        kind = mode or "rb"
        if "t" in kind or "U" in kind or kind[0] not in "rwax":
            raise ValueError(f"Invalid mode: {mode!r}")
        self.name: str = "" if filename is None else os.fspath(filename)
        self.mode = READ if kind[0] == "r" else WRITE
        self.closed = False
        self._own = fileobj is None
        self._file: Any = fileobj
        self._data: Optional[io.BytesIO] = None
        self._packer = zlib.compressobj(compresslevel, zlib.DEFLATED, -15, 8, 0)
        self._crc = 0
        self._size = 0
        if fileobj is None:
            if kind[0] == "r":
                self._file = builtins.open(self.name, "rb")
            elif kind[0] == "w":
                self._file = builtins.open(self.name, "wb")
            elif kind[0] == "a":
                self._file = builtins.open(self.name, "ab")
            else:
                self._file = builtins.open(self.name, "xb")
        if self.mode == WRITE:
            self._write_header(compresslevel, mtime)

    def _write_header(self, level: int, mtime: Optional[float]) -> None:
        name = os.path.basename(self.name)
        if name.endswith(".gz"):
            name = name[:-3]
        try:
            stored = name.encode("latin-1")
        except UnicodeEncodeError:
            stored = b""
        when = time.time() if mtime is None else mtime
        extra = 2 if level == 9 else 4 if level == 1 else 0
        self._file.write(b"\x1f\x8b\x08" + bytes([8 if stored else 0]) + struct.pack("<L", int(when)) + bytes([extra, 255])
                         + (stored + b"\0" if stored else b""))

    def _check(self, mode: str, what: str) -> None:
        if self.closed:
            raise ValueError("I/O operation on closed file")
        if self.mode != mode:
            kind = "write" if mode == READ else "read"
            raise OSError(9, f"{what}() on {kind}-only GzipFile object")

    def _reader(self, what: str) -> io.BytesIO:
        self._check(READ, what)
        if self._data is None:
            raw: bytes = self._file.read()
            self._data = io.BytesIO(decompress(raw))
        return self._data

    def read(self, size: Optional[int] = -1) -> bytes:
        return self._reader("read").read(-1 if size is None else size)

    def read1(self, size: int = -1) -> bytes:
        return self._reader("read1").read(size)

    def readline(self, size: int = -1) -> bytes:
        return self._reader("readline").readline(size)

    def readlines(self) -> list[bytes]:
        return self._reader("read").readlines()

    def __iter__(self) -> Iterator[bytes]:
        while line := self.readline():
            yield line

    def write(self, data: Any) -> int:
        self._check(WRITE, "write")
        block = bytes(data)
        if block:
            self._file.write(self._packer.compress(block))
            self._crc = zlib.crc32(block, self._crc)
            self._size += len(block)
        return len(block)

    def writelines(self, lines: Any) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        if self.mode == WRITE and not self.closed:
            self._file.write(self._packer.flush(zlib.Z_SYNC_FLUSH))
            self._file.flush()

    def tell(self) -> int:
        return self._size if self.mode == WRITE else self._reader("tell").tell()

    def seek(self, offset: int, whence: int = 0) -> int:
        if self.mode == WRITE:
            raise NotImplementedError("PyToCPP: seek() in a gzip file that is written is not supported")
        return self._reader("seek").seek(offset, whence)

    def rewind(self) -> None:
        self.seek(0)

    def readable(self) -> bool:
        return self.mode == READ

    def writable(self) -> bool:
        return self.mode == WRITE

    def seekable(self) -> bool:
        return True

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self.mode == WRITE:
                self._file.write(self._packer.flush() + struct.pack("<LL", self._crc, self._size & 0xFFFFFFFF))
        finally:
            if self._own:
                self._file.close()

    def __enter__(self) -> GzipFile:
        if self.closed:
            raise ValueError("I/O operation on closed file.")
        return self

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        self.close()


class _TextFile:
    """What open() gives in text mode."""

    def __init__(self, file: GzipFile, encoding: str, errors: str, newline: Optional[str]) -> None:
        self.buffer = file
        self.name = file.name
        self.encoding = encoding
        self.errors = errors
        self._newline = newline
        self._text: Optional[io.StringIO] = None

    @property
    def closed(self) -> bool:
        return self.buffer.closed

    def _reader(self) -> io.StringIO:
        if self.buffer.closed:
            raise ValueError("I/O operation on closed file.")
        if self.buffer.mode == WRITE:
            raise io.UnsupportedOperation("not readable")
        if self._text is None:
            text = self.buffer.read().decode(self.encoding, self.errors)
            if self._newline is None:
                text = text.replace("\r\n", "\n").replace("\r", "\n")
            self._text = io.StringIO(text)
        return self._text

    def read(self, size: Optional[int] = -1) -> str:
        return self._reader().read(-1 if size is None else size)

    def readline(self) -> str:
        return self._reader().readline()

    def readlines(self) -> list[str]:
        return self._reader().readlines()

    def __iter__(self) -> Iterator[str]:
        while line := self.readline():
            yield line

    def write(self, text: str) -> int:
        if self.buffer.closed:
            raise ValueError("I/O operation on closed file.")
        if self.buffer.mode == READ:
            raise io.UnsupportedOperation("not writable")
        self.buffer.write(text.encode(self.encoding, self.errors))
        return len(text)

    def writelines(self, lines: Any) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        self.buffer.flush()

    def readable(self) -> bool:
        return self.buffer.readable()

    def writable(self) -> bool:
        return self.buffer.writable()

    def close(self) -> None:
        self.buffer.close()

    def __enter__(self) -> _TextFile:
        if self.buffer.closed:
            raise ValueError("I/O operation on closed file.")
        return self

    def __exit__(self, kind: Any, value: Any, trace: Any) -> None:
        self.close()


def open(filename: Any, mode: str = "rb", compresslevel: int = 9, encoding: Optional[str] = None,
              errors: Optional[str] = None, newline: Optional[str] = None) -> Any:
    if "t" in mode:
        if "b" in mode:
            raise ValueError(f"Invalid mode: {mode!r}")
        if newline not in (None, "", "\n"):
            raise NotImplementedError("PyToCPP: gzip.open() supports newline=None, '' and '\\n'")
    else:
        for name, given in (("encoding", encoding), ("errors", errors), ("newline", newline)):
            if given is not None:
                raise ValueError(f"Argument '{name}' not supported in binary mode")
    kind = mode.replace("t", "")
    if isinstance(filename, (str, Path)):
        file = GzipFile(filename, kind, compresslevel)
    elif hasattr(filename, "read") or hasattr(filename, "write"):
        file = GzipFile(None, kind, compresslevel, filename)
    else:
        raise TypeError("filename must be a str or bytes object, or a file")
    if "t" in mode:
        return _TextFile(file, encoding or "utf-8", errors or "strict", newline)
    return file
