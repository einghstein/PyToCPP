# Python's `zlib`: only the checksums.  C++: pyrt/mod_zlib.hpp, namespace py::zlib.
from _pytocpp import pure

@pure
def crc32(data: B, value: int = 0) -> int: ...
@pure
def adler32(data: B, value: int = 1) -> int: ...
