import io
from io import StringIO, BytesIO
from typing import TextIO, BinaryIO, Union, Any
import sys, copy
class Report:
    def __init__(self, out: TextIO):
        self.out = out
    def line(self, *parts):
        print(*parts, file=self.out)
class Tee:
    def __init__(self, *files): self.files = files
    def write(self, text):
        for f in self.files: f.write(text)
        return len(text)
m = StringIO()
r = Report(m); r.line("x", 1); r.line()
print(repr(m.getvalue()))
t = Tee(StringIO(), m); print("tee", file=t); print(repr(t.files[0].getvalue()), len(m.getvalue()))
def count(f: Union[StringIO, BytesIO]) -> int:
    return len(f.read())
print(count(StringIO("abc")), count(BytesIO(b"abcd")))
def loader(src):
    if isinstance(src, str): src = StringIO(src)
    return [l.rstrip("\n") for l in src]
print(loader("a\nb\n"), loader(StringIO("c\nd")))
b = BytesIO(); 
for i in range(5): b.write(i.to_bytes(2, "big"))
b.seek(0)
while chunk := b.read(3): print(chunk, end=" ")
print()
s = StringIO("k=1\nj=2\n")
print({k: int(v) for k, v in (l.strip().split("=") for l in s)}, s.read() == "")
def swap(f):
    f.seek(0); f.truncate(); f.write("new"); return f.getvalue()
print(swap(s), s.tell(), bool(s), s == s, s != StringIO())
cache: dict[str, StringIO] = {}
cache.setdefault("a", StringIO()).write("one"); cache.setdefault("a", StringIO()).write("two"); print(cache["a"].getvalue())
