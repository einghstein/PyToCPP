"""array: arrays of numbers.  Not here: the typecodes u and w, buffer_info(), and memoryview of an array."""
from __future__ import annotations

import struct
from typing import Any, Iterator

typecodes = "bBuwhHiIlLqQfd"

_SIZES = {"b": 1, "B": 1, "h": 2, "H": 2, "i": 4, "I": 4, "l": 8, "L": 8, "q": 8, "Q": 8, "f": 4, "d": 8}
_WORDS = {"b": "signed char", "B": "unsigned byte integer", "h": "signed short integer", "H": "unsigned short",
          "i": "signed integer", "I": "unsigned int"}


class array:
    def __init__(self, typecode: str, initializer: Any = ()) -> None:
        if typecode in ("u", "w"):
            raise NotImplementedError(f"array with typecode '{typecode}' is not supported by PyToCPP")
        if typecode not in _SIZES:
            raise ValueError("bad typecode (must be b, B, u, w, h, H, i, I, l, L, q, Q, f or d)")
        self.typecode = typecode
        self.itemsize = _SIZES[typecode]
        self._items: list[Any] = []
        if isinstance(initializer, str):
            raise TypeError(f"cannot use a str to initialize an array with typecode '{typecode}'")
        if isinstance(initializer, (bytes, bytearray)):
            self.frombytes(initializer)
        else:
            for x in initializer:
                self._items.append(self._fit(x))

    def _fit(self, x: Any) -> Any:
        """x as the array keeps it."""
        code = self.typecode
        if code in "fd":
            if not isinstance(x, (int, float)):
                raise TypeError(f"must be real number, not {type(x).__name__}")
            value = float(x)
            return value if code == "d" else struct.unpack("f", struct.pack("f", value))[0]
        if not isinstance(x, int):
            raise TypeError(f"'{type(x).__name__}' object cannot be interpreted as an integer")
        number = int(x)
        if code in "ILQ" and number < 0:
            raise OverflowError("can't convert negative int to unsigned" if code == "Q"
                                else "can't convert negative value to unsigned int")
        if code in _WORDS:
            bits = self.itemsize * 8
            low = 0 if code in "BHI" else -(1 << (bits - 1))
            high = (1 << bits) - 1 if code in "BHI" else (1 << (bits - 1)) - 1
            if number < low:
                raise OverflowError(f"{_WORDS[code]} is less than minimum")
            if number > high:
                raise OverflowError(f"{_WORDS[code]} is greater than maximum")
        else:
            struct.pack(code, number)
        return number

    def _like(self, items: list[Any]) -> array:
        made = array(self.typecode)
        made._items = items
        return made

    def _same_kind(self, other: Any) -> array:
        if not isinstance(other, array):
            raise TypeError(f'can only append array (not "{type(other).__name__}") to array')
        if other.typecode != self.typecode:
            raise TypeError("bad argument type for built-in operation")
        return other

    def append(self, x: Any) -> None:
        self._items.append(self._fit(x))

    def extend(self, iterable: Any) -> None:
        if isinstance(iterable, array):
            if iterable.typecode != self.typecode:
                raise TypeError("can only extend with array of same kind")
            self._items.extend(iterable._items[:])
        else:
            for x in iterable:
                self._items.append(self._fit(x))

    def fromlist(self, items: list) -> None:
        self._items.extend([self._fit(x) for x in items])

    def tolist(self) -> list:
        return self._items[:]

    def frombytes(self, buffer: Any) -> None:
        data = bytes(buffer)
        if len(data) % self.itemsize:
            raise ValueError("bytes length not a multiple of item size")
        self._items.extend(struct.unpack(f"={len(data) // self.itemsize}{self._standard()}", data))

    def tobytes(self) -> bytes:
        return struct.pack(f"={len(self._items)}{self._standard()}", *self._items)

    def _standard(self) -> str:
        return {"l": "q", "L": "Q"}.get(self.typecode, self.typecode)

    def tofile(self, f: Any) -> None:
        f.write(self.tobytes())

    def fromfile(self, f: Any, n: int) -> None:
        data = f.read(n * self.itemsize)
        self.frombytes(data)
        if len(data) < n * self.itemsize:
            raise EOFError("read() didn't return enough bytes")

    def byteswap(self) -> None:
        data = self.tobytes()
        size = self.itemsize
        self._items = []
        self.frombytes(b"".join([data[i:i + size][::-1] for i in range(0, len(data), size)]))

    def count(self, x: Any) -> int:
        return self._items.count(x)

    def index(self, x: Any, start: int = 0, stop: int = 9223372036854775807) -> int:
        begin, end, _ = slice(start, stop).indices(len(self._items))
        for i in range(begin, end):
            if self._items[i] == x:
                return i
        raise ValueError("array.index(x): x not in array")

    def insert(self, i: int, x: Any) -> None:
        self._items.insert(i, self._fit(x))

    def pop(self, i: int = -1) -> Any:
        if not self._items:
            raise IndexError("pop from empty array")
        if not -len(self._items) <= i < len(self._items):
            raise IndexError("pop index out of range")
        return self._items.pop(i)

    def remove(self, x: Any) -> None:
        if x not in self._items:
            raise ValueError("array.remove(x): x not in array")
        self._items.remove(x)

    def reverse(self) -> None:
        self._items.reverse()

    def clear(self) -> None:
        self._items.clear()

    def __copy__(self) -> array:
        return self._like(self._items[:])

    def __deepcopy__(self, memo: Any) -> array:
        return self._like(self._items[:])

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[Any]:
        i = 0
        while i < len(self._items):
            yield self._items[i]
            i += 1

    def __contains__(self, x: Any) -> bool:
        return x in self._items

    def __getitem__(self, i: Any) -> Any:
        if isinstance(i, slice):
            return self._like(self._items[i])
        if not isinstance(i, int):
            raise TypeError("array indices must be integers")
        if not -len(self._items) <= i < len(self._items):
            raise IndexError("array index out of range")
        return self._items[i]

    def __setitem__(self, i: Any, x: Any) -> None:
        if isinstance(i, slice):
            if not isinstance(x, array):
                raise TypeError(f'can only assign array (not "{type(x).__name__}") to array slice')
            self._items[i] = self._same_kind(x)._items[:]
            return
        if not isinstance(i, int):
            raise TypeError("array indices must be integers")
        if not -len(self._items) <= i < len(self._items):
            raise IndexError("array assignment index out of range")
        self._items[i] = self._fit(x)

    def __delitem__(self, i: Any) -> None:
        if isinstance(i, int) and not -len(self._items) <= i < len(self._items):
            raise IndexError("array assignment index out of range")
        del self._items[i]

    def __add__(self, other: Any) -> array:
        return self._like(self._items + self._same_kind(other)._items)

    def __iadd__(self, other: Any) -> array:
        if not isinstance(other, array):
            raise TypeError(f'can only extend with array (not "{type(other).__name__}")')
        self.extend(other)
        return self

    def __mul__(self, n: int) -> array:
        return self._like(self._items * n)

    def __rmul__(self, n: int) -> array:
        return self._like(self._items * n)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, array) and self._items == other._items

    def __lt__(self, other: Any) -> bool:
        if not isinstance(other, array):
            return NotImplemented
        return self._items < other._items

    def __le__(self, other: Any) -> bool:
        if not isinstance(other, array):
            return NotImplemented
        return self._items <= other._items

    def __gt__(self, other: Any) -> bool:
        if not isinstance(other, array):
            return NotImplemented
        return self._items > other._items

    def __ge__(self, other: Any) -> bool:
        if not isinstance(other, array):
            return NotImplemented
        return self._items >= other._items

    def __repr__(self) -> str:
        if not self._items:
            return f"array('{self.typecode}')"
        return f"array('{self.typecode}', {self._items!r})"


ArrayType = array
