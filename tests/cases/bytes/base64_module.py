import base64, binascii, hashlib, random, zlib
from base64 import b64encode, b64decode
print(b64encode(b"hello world"), b64encode(b"hello world").decode(), b64decode("aGVsbG8gd29ybGQ="), b64decode(b"aGVsbG8="))
print(base64.urlsafe_b64encode(b"\xfb\xff\xfe"), base64.urlsafe_b64decode("-__-"), b64encode(b"\xfb\xff\xfe", b"-_"), b64decode("-__-", altchars="-_"))
def attempt(name, f):
    try: print(name, f())
    except Exception as e: print(name, type(e).__name__, e)
for s in ["YQ==", "YQ=", "YQ", "Y", "YWJj=", "=YWJj", "YW=J", "YW=Jj", "YWJj\n", "YQ==YQ==", "YQ==x", "é", "====", "a=b=c=", "YWJjZ", "YQ=\n="]:
    for v in (False, True): attempt(repr(s), lambda: b64decode(s, validate=v))
rng = random.Random(3)
encoders = {"64": base64.b64encode, "url": base64.urlsafe_b64encode, "32": base64.b32encode, "32h": base64.b32hexencode, "16": base64.b16encode, "85": base64.b85encode, "z85": base64.z85encode, "a85": base64.a85encode, "old": base64.encodebytes}
decoders = {"64": base64.b64decode, "url": base64.urlsafe_b64decode, "32": base64.b32decode, "32h": base64.b32hexdecode, "16": base64.b16decode, "85": base64.b85decode, "z85": base64.z85decode, "a85": base64.a85decode, "old": base64.decodebytes}
for name, enc in encoders.items():
    dec = decoders[name]
    total = hashlib.md5()
    for n in list(range(40)) + [100, 1000]:
        data = bytes(rng.choice([0, 0, 32, 255, rng.randrange(256)]) for _ in range(n))
        text = enc(data); total.update(text)
        if dec(text) != data: print("lost", name, data)
    print(name, total.hexdigest())
bad = hashlib.md5()
kinds = {}
for i in range(6000):
    text = "".join(rng.choice("aZ9+/=\n-") for _ in range(rng.randrange(12)))
    for strict in (False, True):
        try: out = repr(b64decode(text, validate=strict))
        except binascii.Error as e: out = str(e)
        bad.update((text + out).encode()); 
        if not out.startswith("b"): kinds[out.split("(")[0]] = kinds.get(out.split("(")[0], 0) + 1
print(bad.hexdigest(), sorted(kinds.items()))
other = hashlib.md5()
for i in range(6000):
    text = "".join(rng.choice("ABZ27=mz~!u01y") for _ in range(rng.choice([0, 3, 5, 8, 10, 16])))
    for dec in (base64.b32decode, base64.b85decode, base64.z85decode, base64.a85decode, base64.b16decode, lambda t: base64.b32decode(t, True, "I"), lambda t: base64.b16decode(t, True), lambda t: base64.b32hexdecode(t, casefold=True), lambda t: base64.a85decode(t, foldspaces=True), binascii.unhexlify):
        try: out = repr(dec(text))
        except ValueError as e: out = f"{type(e).__name__} {e}"
        other.update((text + out).encode())
print(other.hexdigest())
for args in [(b"x" * 30, False, 0, False, False), (b" " * 9, True, 5, False, True), (bytes(10), False, 7, True, True), (b"", True, 3, True, True), (b"abc", False, 1, False, True), (b"hello there", False, 8, False, False)]:
    a = base64.a85encode(args[0], foldspaces=args[1], wrapcol=args[2], pad=args[3], adobe=args[4]); print(a, base64.a85decode(a, foldspaces=args[1], adobe=args[4]))
print(base64.a85decode(b"87.cU.Rd.", ignorechars=b"."), base64.b85encode(b"abcde", pad=True), base64.b32decode("me======", casefold=True))
attempt("a85", lambda: base64.a85decode("abc", adobe=True)); attempt("a85", lambda: base64.a85decode("ab\x7f")); attempt("a85", lambda: base64.a85decode("uuuuu"))
attempt("b64 int", lambda: b64decode(5)); attempt("enc str", lambda: b64encode("a")); attempt("alt", lambda: b64encode(b"a", b"-")); attempt("alt", lambda: b64decode("YQ==", "-")); attempt("b32", lambda: base64.b32encode("a")); attempt("b16", lambda: base64.b16decode("aB")); attempt("b16", lambda: base64.b16decode("ABC")); attempt("old", lambda: base64.encodebytes("a"))
print(binascii.hexlify(b"\x01\xab"), binascii.unhexlify("01aB"), binascii.b2a_hex(b"abcdef", ":", 2), binascii.hexlify(b"abcde", b"-", -2), binascii.a2b_hex(b"00ff"))
attempt("hex", lambda: binascii.unhexlify("abc")); attempt("hex", lambda: binascii.unhexlify("zz")); attempt("hex", lambda: binascii.hexlify("ab")); attempt("sep", lambda: binascii.hexlify(b"ab", "--"))
print(binascii.b2a_base64(b"abc"), binascii.b2a_base64(b"abc", newline=False), binascii.a2b_base64("YWJj\n"))
big = bytes(rng.randrange(256) for _ in range(1003))
print(binascii.crc32(b"hello"), zlib.crc32(big), zlib.crc32(big[500:], zlib.crc32(big[:500])), zlib.adler32(big), zlib.crc32(b"hello", -1), zlib.adler32(b""), hex(zlib.crc32(b"")))
print(issubclass(binascii.Error, ValueError))
