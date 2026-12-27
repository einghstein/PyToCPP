"""uuid: identifiers that are unique without asking anybody.

uuid1() uses a random node, not the address of the network card.  `UUID.int` has 128 bits, so it
needs --bigint.  Not here: getnode(), is_safe and SafeUUID.
"""
from __future__ import annotations

import hashlib
import os
import time
from typing import Any, Optional

RESERVED_NCS = "reserved for NCS compatibility"
RFC_4122 = "specified in RFC 4122"
RESERVED_MICROSOFT = "reserved for Microsoft compatibility"
RESERVED_FUTURE = "reserved for future definition"

_HEX = "0123456789abcdef"


def _swapped(b: bytes) -> bytes:
    return b[3::-1] + b[5:3:-1] + b[7:5:-1] + b[8:]


class UUID:
    __slots__ = ("hex",)

    def __init__(self, hex: Optional[str] = None, bytes: Any = None, bytes_le: Any = None,
                 fields: Any = None, int: Any = None, version: Any = None) -> None:
        if [hex, bytes, bytes_le, fields, int].count(None) != 4:
            raise TypeError("one of the hex, bytes, bytes_le, fields, or int arguments must be given")
        digits = ""
        if hex is not None:
            digits = hex.replace("urn:", "").replace("uuid:", "").strip("{}").replace("-", "").lower()
            if len(digits) != 32:
                raise ValueError("badly formed hexadecimal UUID string")
            for c in digits:
                if c not in _HEX:
                    raise ValueError(f"invalid literal for int() with base 16: {digits!r}")
        elif bytes_le is not None:
            if len(bytes_le) != 16:
                raise ValueError("bytes_le is not a 16-char string")
            digits = _swapped(bytes_le).hex()
        elif bytes is not None:
            if len(bytes) != 16:
                raise ValueError("bytes is not a 16-char string")
            digits = bytes.hex()
        elif fields is not None:
            digits = _from_fields(fields)
        else:
            if int < 0 or len(f"{int:x}") > 32:
                raise ValueError("int is out of range (need a 128-bit value)")
            digits = f"{int:032x}"
        if version is not None:
            if not 1 <= version <= 8:
                raise ValueError("illegal version number")
            digits = f"{digits[:12]}{version}{digits[13:16]}{_HEX[_HEX.index(digits[16]) & 3 | 8]}{digits[17:]}"
        self.hex = digits

    def __str__(self) -> str:
        h = self.hex
        return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"

    def __repr__(self) -> str:
        return f"UUID('{self}')"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, UUID):
            return self.hex == other.hex
        return NotImplemented

    def __lt__(self, other: UUID) -> bool:
        return self.hex < other.hex

    def __le__(self, other: UUID) -> bool:
        return self.hex <= other.hex

    def __gt__(self, other: UUID) -> bool:
        return self.hex > other.hex

    def __ge__(self, other: UUID) -> bool:
        return self.hex >= other.hex

    def __hash__(self) -> int:
        return hash(self.hex)

    def __int__(self) -> int:
        return self.int

    @property
    def int(self) -> int:
        return int(self.hex, 16)

    @property
    def bytes(self) -> bytes:
        return bytes.fromhex(self.hex)

    @property
    def bytes_le(self) -> bytes:
        return _swapped(self.bytes)

    @property
    def urn(self) -> str:
        return "urn:uuid:" + str(self)

    @property
    def time_low(self) -> int:
        return int(self.hex[:8], 16)

    @property
    def time_mid(self) -> int:
        return int(self.hex[8:12], 16)

    @property
    def time_hi_version(self) -> int:
        return int(self.hex[12:16], 16)

    @property
    def clock_seq_hi_variant(self) -> int:
        return int(self.hex[16:18], 16)

    @property
    def clock_seq_low(self) -> int:
        return int(self.hex[18:20], 16)

    @property
    def clock_seq(self) -> int:
        return (self.clock_seq_hi_variant & 0x3F) << 8 | self.clock_seq_low

    @property
    def node(self) -> int:
        return int(self.hex[20:], 16)

    @property
    def time(self) -> int:
        return (self.time_hi_version & 0x0FFF) << 48 | self.time_mid << 32 | self.time_low

    @property
    def fields(self) -> tuple[int, int, int, int, int, int]:
        return (self.time_low, self.time_mid, self.time_hi_version, self.clock_seq_hi_variant,
                self.clock_seq_low, self.node)

    @property
    def variant(self) -> str:
        top = self.clock_seq_hi_variant
        if not top & 0x80:
            return RESERVED_NCS
        if not top & 0x40:
            return RFC_4122
        if not top & 0x20:
            return RESERVED_MICROSOFT
        return RESERVED_FUTURE

    @property
    def version(self) -> Optional[int]:
        return int(self.hex[12], 16) if self.variant == RFC_4122 else None


_FIELDS = ((8, "field 1 out of range (need a 32-bit value)"), (4, "field 2 out of range (need a 16-bit value)"),
           (4, "field 3 out of range (need a 16-bit value)"), (2, "field 4 out of range (need an 8-bit value)"),
           (2, "field 5 out of range (need an 8-bit value)"), (12, "field 6 out of range (need a 48-bit value)"))


def _from_fields(fields: Any) -> str:
    if len(fields) != 6:
        raise ValueError("fields is not a 6-tuple")
    text = ""
    for value, (width, message) in zip(fields, _FIELDS):
        if not 0 <= value < 1 << width * 4:
            raise ValueError(message)
        text += f"{value:0{width}x}"
    return text


NAMESPACE_DNS = UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
NAMESPACE_URL = UUID("6ba7b811-9dad-11d1-80b4-00c04fd430c8")
NAMESPACE_OID = UUID("6ba7b812-9dad-11d1-80b4-00c04fd430c8")
NAMESPACE_X500 = UUID("6ba7b814-9dad-11d1-80b4-00c04fd430c8")

_node: list[int] = []
_last: list[int] = [0]


def uuid1(node: Optional[int] = None, clock_seq: Optional[int] = None) -> UUID:
    now = time.time_ns() // 100 + 0x01B21DD213814000
    if now <= _last[0]:
        now = _last[0] + 1
    _last[0] = now
    if node is None:
        if not _node:
            _node.append(int.from_bytes(os.urandom(6), "big") | 1 << 40)
        node = _node[0]
    if clock_seq is None:
        clock_seq = int.from_bytes(os.urandom(2), "big") & 0x3FFF
    return UUID(fields=(now & 0xFFFFFFFF, now >> 32 & 0xFFFF, now >> 48 & 0x0FFF, clock_seq >> 8 & 0x3F,
                        clock_seq & 0xFF, node), version=1)


def _name_bytes(name: Any) -> bytes:
    return name.encode("utf-8") if isinstance(name, str) else name


def uuid3(namespace: UUID, name: Any) -> UUID:
    return UUID(bytes=hashlib.md5(namespace.bytes + _name_bytes(name)).digest(), version=3)


def uuid4() -> UUID:
    return UUID(bytes=os.urandom(16), version=4)


def uuid5(namespace: UUID, name: Any) -> UUID:
    return UUID(bytes=hashlib.sha1(namespace.bytes + _name_bytes(name)).digest()[:16], version=5)
