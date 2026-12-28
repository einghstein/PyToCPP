"""Windows-1252, unicode-escape, and an encoding of the program's own."""
import codecs
import tempfile
from pathlib import Path

good = bytes(b for b in range(256) if b not in (0x81, 0x8D, 0x8F, 0x90, 0x9D))
text = good.decode("cp1252")
print(text[120:165], text.encode("windows-1252") == good, "€ “x” ž".encode("cp1252"))
for bad in (lambda: b"a\x81b".decode("cp1252"), lambda: "a\u0100\u0101b".encode("cp1252"), lambda: "\x81".encode("cp1252"),
            lambda: codecs.decode("a\\x4", "unicode-escape"), lambda: codecs.lookup("nothing")):
    try:
        print(bad())
    except (UnicodeError, LookupError) as e:
        print(type(e).__name__, e)
print(b"a\x81b".decode("cp1252", "replace"), "aĀb".encode("cp1252", "replace"), b"a\x81b".decode("cp1252", "ignore"))
path = Path(tempfile.mkdtemp()) / "old.txt"
with open(path, "w", encoding="cp1252") as f:
    f.write("smart ‘quotes’ €5\nsecond\n")
with open(path, encoding="cp1252") as f:
    print(f.read(9), f.readlines(), path.read_bytes()[:8])
print(codecs.decode(r"tab\tq\'\x41\u017e\101\U0001F600", "unicode-escape"), codecs.lookup("windows-1252").name)


class Shifted(codecs.Codec):
    def encode(self, input, errors="strict"):
        return codecs.charmap_encode(input, errors, TABLE)

    def decode(self, input, errors="strict"):
        return codecs.charmap_decode(input, errors, LETTERS)


LETTERS = "".join(chr(c if c < 128 else c + 0xF700) for c in range(256))
TABLE = codecs.charmap_build(LETTERS)
info = codecs.CodecInfo(name="shifted", encode=Shifted().encode, decode=Shifted().decode)
print(info.name, info.decode(b"ab\x80\xff"), info.encode("ab\uf780"))
try:
    info.encode("aéb")
except UnicodeEncodeError as e:
    print(e)
