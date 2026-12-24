from enum import IntEnum, IntFlag, Enum
import struct, json, math
class A(IntEnum):
    X = 1
    Y = 2
class F(IntFlag):
    R = 4
    W = 2
print(struct.pack("<BB", A.X, F.R | F.W), bytes([A.X, A.Y]), [10, 20, 30][A.Y], range(A.Y), json.dumps(A.X), math.sqrt(F.R), chr(65 + A.X), "ab" * A.Y, (5).to_bytes(A.Y, "big"), max(A.X, 0), int(A.X), hex(A.Y), f"{A.X:03d}", "%d" % A.Y, sum([A.X, A.Y]), divmod(7, A.Y), round(2.567, A.Y), "a,b,c".split(",", A.X), math.gcd(4, A.Y), [1, 2, 3][A.X:], struct.pack("<d", A.X))
xs = [A.X, 5]; print(struct.pack("2B", *xs), sorted([A.Y, 1, A.X]))
from typing import Any
def pick(seq: Any, i: Any): return seq[i], seq[:i], "abcdef"[i:], bytes(i)
print(pick([5, 6, 7], A.Y), pick((1, 2, 3, 4), F.W))
class Slot:
    def __init__(self, n): self.n = n
    def __index__(self): return self.n
def at(seq: Any, i: Any): return seq[i]
print(at([1, 2, 3], Slot(1)), at("xyz", Slot(-1)), struct.pack("<H", Slot(258)), list(range(3))[A.X])
try: at([1], "a")
except TypeError as e: print(e)
