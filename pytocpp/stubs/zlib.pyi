# Python's `zlib`.  C++: pyrt/mod_zlib.hpp, namespace py::zlib.  Not supported: zdict=, copy().
from _pytocpp import cpp, prop, pure, ref

class error(Exception): ...

DEFLATED: int
DEF_BUF_SIZE: int
DEF_MEM_LEVEL: int
MAX_WBITS: int
Z_BEST_COMPRESSION: int
Z_BEST_SPEED: int
Z_DEFAULT_COMPRESSION: int
Z_DEFAULT_STRATEGY: int
Z_FILTERED: int
Z_FINISH: int
Z_FULL_FLUSH: int
Z_HUFFMAN_ONLY: int
Z_NO_COMPRESSION: int
Z_NO_FLUSH: int
Z_SYNC_FLUSH: int

@pure
def crc32(data: B, value: int = 0) -> int: ...
@pure
def adler32(data: B, value: int = 1) -> int: ...
def compress(data: B, level: int = -1, wbits: int = 15) -> bytes: ...
def decompress(data: B, wbits: int = 15, bufsize: int = 16384) -> bytes: ...

@ref
@cpp("py::zlib::Compress")
class _Compress:
    def compress(self, data: B) -> bytes: ...
    def flush(self, mode: int = 4) -> bytes: ...

@ref
@cpp("py::zlib::Decompress")
class _Decompress:
    @prop
    def eof(self) -> bool: ...
    @prop
    def unused_data(self) -> bytes: ...
    @prop
    def unconsumed_tail(self) -> bytes: ...
    def decompress(self, data: B, max_length: int = 0) -> bytes: ...
    def flush(self, length: int = 16384) -> bytes: ...

def compressobj(level: int = -1, method: int = 8, wbits: int = 15, memLevel: int = 8, strategy: int = 0) -> _Compress: ...
def decompressobj(wbits: int = 15) -> _Decompress: ...
