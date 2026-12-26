"""unicodedata: properties of every character, names, and the four normal forms."""
import hashlib
import unicodedata


def digest(lines) -> str:
    h = hashlib.sha256()
    for line in lines:
        h.update(line.encode())
    return h.hexdigest()[:16]


CHARS = [chr(c) for c in range(0x110000) if not 0xD800 <= c < 0xE000]
print(unicodedata.unidata_version)
print("properties", digest(f"{unicodedata.category(c)}{unicodedata.bidirectional(c)}{unicodedata.combining(c)}{unicodedata.east_asian_width(c)}" for c in CHARS))
print("decomposition", digest(unicodedata.decomposition(c) + ";" for c in CHARS))
print("names", digest(str(unicodedata.name(c, "-")) + ";" for c in CHARS))
for form in ("NFC", "NFD", "NFKC", "NFKD"):
    print(form, digest(unicodedata.normalize(form, c) + ";" for c in CHARS))
    print(ascii(unicodedata.normalize(form, "e\u0301\u0323 \u1100\u1161\u11a8 ﬁ Å q\u0307\u0323 \u0301x")), unicodedata.is_normalized(form, "é"))
marks = [c for c in CHARS[:0x3000] if unicodedata.combining(c)]
mixed = ["a" + marks[i] + marks[i * 7 % len(marks)] + "o" + marks[i * 3 % len(marks)] for i in range(len(marks))]
print("marks", digest(unicodedata.normalize(f, m) for f in ("NFC", "NFD") for m in mixed))
print(unicodedata.name("é"), unicodedata.name("\n", "none"), unicodedata.name("한"))
for bad in ("\n", "ab"):
    try:
        print(unicodedata.name(bad))
    except (ValueError, TypeError) as e:
        print(type(e).__name__)
