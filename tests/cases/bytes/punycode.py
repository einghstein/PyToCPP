"""The punycode codec, with made-up words against CPython."""
import random

rng = random.Random(5)
ALPHABETS = ["abcxyz019-", "äöüßéžč", "ドメインテスト", "ابتثج", "😀😁𝔘", "aB-ü中"]
total = 0
for _ in range(3000):
    word = "".join(rng.choice(rng.choice(ALPHABETS)) for _ in range(rng.randrange(0, 14)))
    code = word.encode("punycode")
    assert code.decode("punycode") == word, word
    total = (total * 31 + sum(code) + len(code)) % 1_000_003
print(total)
print("bücher".encode("punycode"), b"BCHER-KVA".decode("Punycode"), str(b"eckwd4c7c", "punycode"), "abc".encode("punycode"), "".encode("punycode"))
for bad in (b"a-b!", b"bcher-kv", b"\xff-a", b"99999999", b"-"):
    try:
        print(repr(bad.decode("punycode")))
    except UnicodeDecodeError as e:
        print(type(e).__name__, e.encoding)
