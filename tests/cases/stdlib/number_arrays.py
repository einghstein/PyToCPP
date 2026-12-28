"""The module array, with random operations, and its errors."""
import array
import io
import random

rng = random.Random(11)


def attempt(name, f):
    try:
        print(name, f())
    except (TypeError, ValueError, IndexError, OverflowError, EOFError) as e:
        print(name, type(e).__name__, e)


LIMITS = {"b": 127, "B": 255, "h": 32767, "H": 65535, "i": 2**31 - 1, "I": 2**32 - 1, "l": 2**62, "q": 2**62, "L": 2**62}
for code, top in LIMITS.items():
    a = array.array(code, [rng.randrange(top) for _ in range(6)])
    b = array.array(code, a.tobytes())
    assert a == b and a.itemsize * 6 == len(a.tobytes())
    b.append(top)
    b.extend([1, 2])
    if code != "L":                                # swapped, it can need more than 63 bits
        b.byteswap()
        b.byteswap()
    print(a, len(b), b[-3:], b[2], a < b, top in b, b.index(top), b.count(1))
f = array.array("f", [0.1, 2, -3.5])
d = array.array("d", (x / 3 for x in range(3)))
print(f, d, sum(d), f.tobytes().hex(), array.array("i"))
a = array.array("i", range(10))
a[2:4] = array.array("i", [7, 7, 7])
del a[0]
a[0] = -5
a.insert(1, 99)
a.remove(7)
a.reverse()
print(a, a.pop(), a.pop(0), a + a[:1], a[:2] * 2, a[::3], max(a), sorted(a), a.tolist())
a += array.array("i", [1])
out = io.BytesIO()
a.tofile(out)
back = array.array("i")
back.fromfile(io.BytesIO(out.getvalue()), len(a))
print(back == a, isinstance(a, array.array), a == [1], array.array("b", [1]) == array.array("d", [1]))
attempt("big", lambda: array.array("b", [128]))
attempt("small", lambda: array.array("H", [-1]))
attempt("unsigned", lambda: array.array("I", [-1]))
attempt("float", lambda: array.array("i", [1.5]))
attempt("text", lambda: array.array("d", ["a"]))
attempt("code", lambda: array.array("x"))
attempt("str", lambda: array.array("i", "ab"))
attempt("bytes", lambda: array.array("i", b"abc"))
attempt("index", lambda: a[100])
attempt("list", lambda: a + [1])
attempt("missing", lambda: a.index(12345))
attempt("empty", lambda: array.array("i").pop())
attempt("eof", lambda: array.array("i").fromfile(io.BytesIO(b"1234567"), 2))
attempt("eof 2", lambda: array.array("i").fromfile(io.BytesIO(b"12345678"), 3))
