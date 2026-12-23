"""An uncaught UnicodeDecodeError ends the program like Python does."""
data = b"abc\xff"
try:
    data.decode()
except UnicodeDecodeError as e:
    print(e.encoding, e.object, e.start, e.end, e.reason, isinstance(e, ValueError), e.args)
try:
    "x\u20ac\u20ac".encode("latin-1")
except UnicodeEncodeError as e:
    print(e.encoding, e.object, e.start, e.end, e.reason, e.object[e.start:e.end])
try:
    raise UnicodeDecodeError("utf-8", b"abc", 1, 2, "just so")
except UnicodeError as e:
    print(repr(e), str(e))
print(data.decode(errors="replace"), data.decode("latin-1"), data.decode(errors="ignore"))
data.decode("ascii")
