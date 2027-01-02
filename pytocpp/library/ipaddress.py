"""ipaddress for IPv4.  IPv6 addresses do not fit in the program's 64-bit integers and are refused."""
from __future__ import annotations

from typing import Any, Iterable, Iterator, Optional

IPV4LENGTH = 32
IPV6LENGTH = 128
_ALL_ONES = 0xFFFFFFFF


class AddressValueError(ValueError):
    """A Value Error related to the address."""


class NetmaskValueError(ValueError):
    """A Value Error related to the netmask."""


def _no_ipv6() -> None:
    raise NotImplementedError("PyToCPP: ipaddress supports IPv4 only")


def _parse_octet(octet: str) -> int:
    if not octet:
        raise ValueError("Empty octet not permitted")
    if not (octet.isascii() and octet.isdigit()):
        raise ValueError(f"Only decimal digits permitted in {octet!r}")
    if len(octet) > 3:
        raise ValueError(f"At most 3 characters permitted in {octet!r}")
    if octet != "0" and octet[0] == "0":
        raise ValueError(f"Leading zeros are not permitted in {octet!r}")
    value = int(octet)
    if value > 255:
        raise ValueError(f"Octet {value} (> 255) not permitted")
    return value


def _to_int(text: str) -> int:
    if not text:
        raise AddressValueError("Address cannot be empty")
    octets = text.split(".")
    if len(octets) != 4:
        raise AddressValueError(f"Expected 4 octets in {text!r}")
    value = 0
    for octet in octets:
        try:
            value = value << 8 | _parse_octet(octet)
        except ValueError as e:
            raise AddressValueError(f"{e} in {text!r}") from None
    return value


def _to_text(value: int) -> str:
    return f"{value >> 24 & 255}.{value >> 16 & 255}.{value >> 8 & 255}.{value & 255}"


def _zero_bits(number: int, bits: int) -> int:
    """How many of the lowest bits are 0."""
    if number == 0:
        return bits
    return min(bits, (~number & (number - 1)).bit_length())


def _address_value(address: Any) -> int:
    if isinstance(address, int):
        number: int = address
        if number < 0:
            raise AddressValueError(f"{number} (< 0) is not permitted as an IPv4 address")
        if number > _ALL_ONES:
            raise AddressValueError(f"{number} (>= 2**32) is not permitted as an IPv4 address")
        return number
    if isinstance(address, bytes):
        if len(address) != 4:
            raise AddressValueError(f"{address!r} (len {len(address)} != 4) is not permitted as an IPv4 address")
        return int.from_bytes(address, "big")
    text = str(address)
    if "/" in text:
        raise AddressValueError(f"Unexpected '/' in {address!r}")
    return _to_int(text)


def _mask_of(prefixlen: int) -> int:
    return _ALL_ONES ^ (_ALL_ONES >> prefixlen)


def _prefix_of_mask(mask: int) -> int:
    """-1 if ones and zeros are mixed"""
    prefixlen = 32 - _zero_bits(mask, 32)
    return prefixlen if _mask_of(prefixlen) == mask else -1


def _prefix_of(arg: Any) -> int:
    if isinstance(arg, int):
        number: int = arg
        if not 0 <= number <= 32:
            raise NetmaskValueError(f"{number} is not a valid netmask")
        return number
    text: str = arg
    if text.isascii() and text.isdigit():
        if len(text) < 10 and int(text) <= 32:
            return int(text)
    try:
        mask = _to_int(text)
    except AddressValueError:
        raise NetmaskValueError(f"{text!r} is not a valid netmask") from None
    found = _prefix_of_mask(mask)
    if found < 0:
        found = _prefix_of_mask(mask ^ _ALL_ONES)
    if found < 0:
        raise NetmaskValueError(f"{text!r} is not a valid netmask")
    return found


def _split(address: Any) -> tuple[Any, Any]:
    if isinstance(address, (bytes, int)):
        return address, 32
    if isinstance(address, tuple):
        return address[0], address[1] if len(address) > 1 else 32
    parts = str(address).split("/")
    if len(parts) > 2:
        raise AddressValueError(f"Only one '/' permitted in {address!r}")
    return parts[0], parts[1] if len(parts) > 1 else 32


class IPv4Address:
    """One IPv4 address."""

    def __init__(self, address: Any) -> None:
        self._ip: int = _address_value(address)

    @property
    def version(self) -> int:
        return 4

    @property
    def max_prefixlen(self) -> int:
        return 32

    @property
    def packed(self) -> bytes:
        return self._ip.to_bytes(4, "big")

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def exploded(self) -> str:
        return str(self)

    @property
    def reverse_pointer(self) -> str:
        return ".".join(reversed(_to_text(self._ip).split("."))) + ".in-addr.arpa"

    def __int__(self) -> int:
        return self._ip

    def __str__(self) -> str:
        return _to_text(self._ip)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({str(self)!r})"

    def __format__(self, spec: str) -> str:
        if spec and spec[-1] in "bnxX":
            raise NotImplementedError("PyToCPP: an address cannot be written as a number with a format")
        if spec and spec[-1] != "s":
            raise TypeError(f"unsupported format string passed to {type(self).__name__}.__format__")
        return format(str(self), spec)

    def __hash__(self) -> int:
        return hash(hex(self._ip))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, IPv4Interface):
            return False
        return isinstance(other, IPv4Address) and self._ip == other._ip

    def __lt__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Address):
            return NotImplemented
        return self._ip < other._ip

    def __le__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Address):
            return NotImplemented
        return self._ip < other._ip or self == other

    def __gt__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Address):
            return NotImplemented
        return not self._ip < other._ip and self != other

    def __ge__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Address):
            return NotImplemented
        return not self._ip < other._ip

    def __add__(self, other: int) -> IPv4Address:
        return IPv4Address(self._ip + other)

    def __sub__(self, other: int) -> IPv4Address:
        return IPv4Address(self._ip - other)

    def _within(self, network: int, prefixlen: int) -> bool:
        return self._ip & _mask_of(prefixlen) == network

    @property
    def is_multicast(self) -> bool:
        return self._within(0xE0000000, 4)

    @property
    def is_reserved(self) -> bool:
        return self._within(0xF0000000, 4)

    @property
    def is_loopback(self) -> bool:
        return self._within(0x7F000000, 8)

    @property
    def is_link_local(self) -> bool:
        return self._within(0xA9FE0000, 16)

    @property
    def is_unspecified(self) -> bool:
        return self._ip == 0

    @property
    def is_private(self) -> bool:
        return any(self._within(n, p) for n, p in _PRIVATE) and self._ip not in _NOT_PRIVATE

    @property
    def is_global(self) -> bool:
        return not self._within(0x64400000, 10) and not self.is_private


_PRIVATE: list[tuple[int, int]] = [
    (0x00000000, 8), (0x0A000000, 8), (0x7F000000, 8), (0xA9FE0000, 16), (0xAC100000, 12), (0xC0000000, 24), (0xC00000AA, 31),
    (0xC0000200, 24), (0xC0A80000, 16), (0xC6120000, 15), (0xC6336400, 24), (0xCB007100, 24), (0xF0000000, 4), (0xFFFFFFFF, 32)]
_NOT_PRIVATE: list[int] = [0xC0000009, 0xC000000A]


class IPv4Network:
    """A block of addresses, such as 192.168.0.0/16."""

    def __init__(self, address: Any, strict: bool = True) -> None:
        addr, mask = _split(address)
        given = _address_value(addr)
        self._prefixlen: int = _prefix_of(mask)
        self._first: int = given & _mask_of(self._prefixlen)
        if strict and self._first != given:
            raise ValueError(f"{_to_text(given)}/{self._prefixlen} has host bits set")

    @property
    def _last(self) -> int:
        return self._first | (_ALL_ONES >> self._prefixlen)

    @property
    def version(self) -> int:
        return 4

    @property
    def max_prefixlen(self) -> int:
        return 32

    @property
    def prefixlen(self) -> int:
        return self._prefixlen

    @property
    def network_address(self) -> IPv4Address:
        return IPv4Address(self._first)

    @property
    def broadcast_address(self) -> IPv4Address:
        return IPv4Address(self._last)

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(_mask_of(self._prefixlen))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(_ALL_ONES >> self._prefixlen)

    @property
    def num_addresses(self) -> int:
        return self._last - self._first + 1

    @property
    def with_prefixlen(self) -> str:
        return str(self)

    @property
    def with_netmask(self) -> str:
        return f"{_to_text(self._first)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{_to_text(self._first)}/{self.hostmask}"

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def exploded(self) -> str:
        return str(self)

    def __str__(self) -> str:
        return f"{_to_text(self._first)}/{self._prefixlen}"

    def __repr__(self) -> str:
        return f"{type(self).__name__}({str(self)!r})"

    def __hash__(self) -> int:
        return hash(self._first ^ _mask_of(self._prefixlen))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, IPv4Network) and self._first == other._first and self._prefixlen == other._prefixlen

    def __lt__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Network):
            return NotImplemented
        return (self._first, self._prefixlen) < (other._first, other._prefixlen)

    def __le__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Network):
            return NotImplemented
        return (self._first, self._prefixlen) <= (other._first, other._prefixlen)

    def __gt__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Network):
            return NotImplemented
        return (self._first, self._prefixlen) > (other._first, other._prefixlen)

    def __ge__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Network):
            return NotImplemented
        return (self._first, self._prefixlen) >= (other._first, other._prefixlen)

    def __iter__(self) -> Iterator[IPv4Address]:
        for n in range(self._first, self._last + 1):
            yield IPv4Address(n)

    def __getitem__(self, n: int) -> IPv4Address:
        at = self._first + n if n >= 0 else self._last + n + 1
        if not self._first <= at <= self._last:
            raise IndexError("address out of range")
        return IPv4Address(at)

    def __contains__(self, other: Any) -> bool:
        if isinstance(other, IPv4Network):
            return False
        if not isinstance(other, IPv4Address):
            raise AttributeError(f"'{type(other).__name__}' object has no attribute '_version'")
        return self._first <= other._ip <= self._last

    def hosts(self) -> Iterator[IPv4Address]:
        inner = self._prefixlen < 31
        for n in range(self._first + inner, self._last + 1 - inner):
            yield IPv4Address(n)

    def overlaps(self, other: IPv4Network) -> bool:
        return self._first <= other._last and other._first <= self._last

    def subnet_of(self, other: Any) -> bool:
        if not isinstance(other, IPv4Network):
            raise TypeError(f"Unable to test subnet containment between {self} and {other}")
        return other._first <= self._first and other._last >= self._last

    def supernet_of(self, other: Any) -> bool:
        if not isinstance(other, IPv4Network):
            raise TypeError(f"Unable to test subnet containment between {other} and {self}")
        return self._first <= other._first and self._last >= other._last

    def compare_networks(self, other: IPv4Network) -> int:
        return -1 if self < other else 1 if self > other else 0

    def subnets(self, prefixlen_diff: int = 1, new_prefix: Optional[int] = None) -> Iterator[IPv4Network]:
        if self._prefixlen == 32:
            yield self
            return
        if new_prefix is not None:
            if new_prefix < self._prefixlen:
                raise ValueError("new prefix must be longer")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            prefixlen_diff = new_prefix - self._prefixlen
        if prefixlen_diff < 0:
            raise ValueError("prefix length diff must be > 0")
        longer = self._prefixlen + prefixlen_diff
        if longer > 32:
            raise ValueError(f"prefix length diff {longer} is invalid for netblock {self}")
        for first in range(self._first, self._last + 1, 1 << (32 - longer)):
            yield IPv4Network((first, longer))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: Optional[int] = None) -> IPv4Network:
        if self._prefixlen == 0:
            return self
        if new_prefix is not None:
            if new_prefix > self._prefixlen:
                raise ValueError("new prefix must be shorter")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            prefixlen_diff = self._prefixlen - new_prefix
        shorter = self._prefixlen - prefixlen_diff
        if shorter < 0:
            raise ValueError(f"current prefixlen is {self._prefixlen}, cannot have a prefixlen_diff of {prefixlen_diff}")
        if prefixlen_diff < 0:
            raise ValueError("negative shift count")
        return IPv4Network((self._first & _mask_of(shorter), shorter))

    def address_exclude(self, other: Any) -> Iterator[IPv4Network]:
        if not isinstance(other, IPv4Network):
            raise TypeError(f"{other} is not a network object")
        if not other.subnet_of(self):
            raise ValueError(f"{other} not contained in {self}")
        part: IPv4Network = self
        while part != other:
            low, high = part.subnets()
            if other.subnet_of(low):
                yield high
                part = low
            else:
                yield low
                part = high

    @property
    def is_multicast(self) -> bool:
        return self.network_address.is_multicast and self.broadcast_address.is_multicast

    @property
    def is_reserved(self) -> bool:
        return self.network_address.is_reserved and self.broadcast_address.is_reserved

    @property
    def is_loopback(self) -> bool:
        return self.network_address.is_loopback and self.broadcast_address.is_loopback

    @property
    def is_link_local(self) -> bool:
        return self.network_address.is_link_local and self.broadcast_address.is_link_local

    @property
    def is_unspecified(self) -> bool:
        return self._first == 0 and self._last == 0

    @property
    def is_private(self) -> bool:
        a, b = self.network_address, self.broadcast_address
        return any(a._within(n, p) and b._within(n, p) for n, p in _PRIVATE) and a._ip not in _NOT_PRIVATE and b._ip not in _NOT_PRIVATE

    @property
    def is_global(self) -> bool:
        a, b = self.network_address, self.broadcast_address
        return not (a._within(0x64400000, 10) and b._within(0x64400000, 10)) and not self.is_private


class IPv4Interface(IPv4Address):
    """An address and the network it is in."""

    def __init__(self, address: Any) -> None:
        addr, mask = _split(address)
        super().__init__(addr)
        self.network: IPv4Network = IPv4Network((self._ip, mask), strict=False)

    @property
    def ip(self) -> IPv4Address:
        return IPv4Address(self._ip)

    @property
    def netmask(self) -> IPv4Address:
        return self.network.netmask

    @property
    def hostmask(self) -> IPv4Address:
        return self.network.hostmask

    @property
    def with_prefixlen(self) -> str:
        return str(self)

    @property
    def with_netmask(self) -> str:
        return f"{_to_text(self._ip)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{_to_text(self._ip)}/{self.hostmask}"

    def __str__(self) -> str:
        return f"{_to_text(self._ip)}/{self.network._prefixlen}"

    def __hash__(self) -> int:
        return hash((self._ip, self.network._prefixlen, self.network._first))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, IPv4Interface) and self._ip == other._ip and self.network == other.network

    def _key(self) -> tuple[int, int, int]:
        return self.network._first, self.network._prefixlen, self._ip

    def __lt__(self, other: Any) -> bool:
        if not isinstance(other, IPv4Interface):
            raise NotImplementedError("PyToCPP: an interface can be compared with interfaces only")
        return self._key() < other._key()

    def __le__(self, other: Any) -> bool:
        return self < other or self == other

    def __gt__(self, other: Any) -> bool:
        return not self < other and self != other

    def __ge__(self, other: Any) -> bool:
        return not self < other


def _check_version(address: Any) -> None:
    if isinstance(address, str) and ":" in address or isinstance(address, bytes) and len(address) == 16:
        _no_ipv6()
    if isinstance(address, int) and not isinstance(address, bool) and address > _ALL_ONES:
        _no_ipv6()


def ip_address(address: Any) -> IPv4Address:
    _check_version(address)
    try:
        return IPv4Address(address)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 address")


def ip_network(address: Any, strict: bool = True) -> IPv4Network:
    _check_version(address)
    try:
        return IPv4Network(address, strict)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 network")


def ip_interface(address: Any) -> IPv4Interface:
    _check_version(address)
    try:
        return IPv4Interface(address)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 interface")


def v4_int_to_packed(address: int) -> bytes:
    if not 0 <= address <= _ALL_ONES:
        raise ValueError("Address negative or too large for IPv4")
    return address.to_bytes(4, "big")


def summarize_address_range(first: Any, last: Any) -> Iterator[IPv4Network]:
    if not (isinstance(first, IPv4Address) and isinstance(last, IPv4Address)):
        raise TypeError("first and last must be IP addresses, not networks")
    if first > last:
        raise ValueError("last IP address must be greater than first")
    at, end = first._ip, last._ip
    while at <= end:
        bits = min(_zero_bits(at, 32), (end - at + 1).bit_length() - 1)
        yield IPv4Network((at, 32 - bits))
        at += 1 << bits


def collapse_addresses(addresses: Iterable[Any]) -> Iterator[IPv4Network]:
    blocks: list[tuple[int, int]] = []                        # first and last address
    for x in addresses:
        if isinstance(x, IPv4Network):
            blocks.append((x._first, x._last))
        elif isinstance(x, IPv4Address):
            blocks.append((x._ip, x._ip))
        else:
            raise AttributeError(f"'{type(x).__name__}' object has no attribute '_prefixlen'")
    blocks.sort()
    joined: list[tuple[int, int]] = []
    for first, last in blocks:
        if joined and first <= joined[-1][1] + 1:
            joined[-1] = (joined[-1][0], max(joined[-1][1], last))
        else:
            joined.append((first, last))
    for first, last in joined:
        yield from summarize_address_range(IPv4Address(first), IPv4Address(last))


def get_mixed_type_key(obj: Any) -> Any:
    if isinstance(obj, IPv4Network):
        return (4, obj.network_address, obj.netmask)
    if isinstance(obj, IPv4Address):
        return (4, obj)
    raise NotImplementedError("PyToCPP: get_mixed_type_key() supports addresses and networks only")
