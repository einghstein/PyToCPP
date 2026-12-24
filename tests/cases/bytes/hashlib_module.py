import hashlib, hmac
from hashlib import sha256
import random
NAMES = ["md5", "sha1", "sha224", "sha256", "sha384", "sha512", "sha3_224", "sha3_256", "sha3_384", "sha3_512", "blake2b", "blake2s"]
rng = random.Random(5)
sizes = [0, 1, 3, 55, 56, 57, 63, 64, 65, 71, 72, 73, 103, 104, 105, 111, 112, 113, 119, 120, 127, 128, 129, 135, 136, 137, 143, 144, 145, 167, 168, 169, 255, 256, 257, 1000]
for name in NAMES:
    total = hashlib.sha256()
    for n in sizes:
        data = bytes(rng.randrange(256) for _ in range(n))
        h = hashlib.new(name, data); total.update(h.digest())
        g = hashlib.new(name)
        i = 0
        while i < n:
            step = rng.randrange(1, 90); g.update(data[i:i + step]); g.hexdigest(); i += step
        if g.digest() != h.digest() or g.hexdigest() != h.digest().hex(): print("differs", name, n)
    print(name, total.hexdigest(), h.name, h.digest_size, h.block_size, len(h.digest()))
for f in (hashlib.shake_128, hashlib.shake_256):
    print(f(b"abc").hexdigest(10), f(bytes(168)).hexdigest(200), f().digest(3), f().digest_size)
print(hashlib.md5(b"").hexdigest(), hashlib.sha1(b"The quick brown fox").hexdigest(), sha256("žluťoučký".encode()).hexdigest())
print(hashlib.sha512(bytearray(b"x")).hexdigest()[:20], hashlib.sha3_256(b"q" * 136).hexdigest(), hashlib.md5(usedforsecurity=False).hexdigest())
print(hashlib.blake2b(b"a", digest_size=20, key=b"key", salt=b"salt", person=b"me").hexdigest(), hashlib.blake2s(b"a" * 64, digest_size=8, key=b"k" * 32).hexdigest(), hashlib.blake2b(key=b"k").hexdigest()[:9])
h = hashlib.sha256(b"a"); c = h.copy(); c.update(b"b"); print(h.hexdigest()[:8], c.hexdigest()[:8], h.hexdigest() == sha256(b"a").hexdigest())
def attempt(name, f):
    try: print(name, f())
    except Exception as e: print(name, type(e).__name__, e)
attempt("sha", lambda: hashlib.sha256("a")); attempt("sha", lambda: hashlib.sha256(5)); attempt("upd", lambda: hashlib.sha256().update("a")); attempt("new", lambda: hashlib.new("foo")); attempt("new", lambda: hashlib.new("SHA256").name); attempt("shake", lambda: hashlib.shake_128().hexdigest()); 
attempt("blake", lambda: hashlib.blake2b(digest_size=65)); attempt("blake", lambda: hashlib.blake2b(key=bytes(65))); attempt("blake", lambda: hashlib.blake2b(salt=bytes(17))); attempt("blake", lambda: hashlib.blake2s(person=bytes(17))); attempt("blake", lambda: hashlib.blake2s(digest_size=0))
m = hmac.new(b"k", b"m", "sha256"); print(m.name, m.digest_size, m.block_size, m.hexdigest())
m.update(b"more"); n = m.copy(); n.update(b"!"); print(m.hexdigest(), n.digest())
print(hmac.new(b"K" * 200, digestmod=hashlib.md5).hexdigest(), hmac.new(b"k", b"m", hashlib.sha512).hexdigest()[:30], hmac.digest(b"k", b"m", "md5"))
attempt("hm", lambda: hmac.new("k", b"m", "sha256")); attempt("hm", lambda: hmac.new(b"k", "m", "sha256")); attempt("hm", lambda: hmac.new(b"k", b"m")); attempt("hm", lambda: hmac.new(b"k", b"m", "foo"))
print(hmac.compare_digest("a", "a"), hmac.compare_digest(b"a", b"b"), hmac.compare_digest(m.hexdigest(), m.hexdigest()))
attempt("cmp", lambda: hmac.compare_digest("a", b"a")); attempt("cmp", lambda: hmac.compare_digest("é", "a")); attempt("cmp", lambda: hmac.compare_digest(1, 2))
print(hashlib.pbkdf2_hmac("sha256", b"pw", b"salt", 100).hex(), hashlib.pbkdf2_hmac("sha1", b"pw", b"salt", 3, 50).hex())
attempt("pb", lambda: hashlib.pbkdf2_hmac("sha256", b"pw", b"salt", 0)); attempt("pb", lambda: hashlib.pbkdf2_hmac("sha256", b"pw", b"salt", 1, 0))
block, nonce = "block 7", 0
while not sha256(f"{block}{nonce}".encode()).hexdigest().startswith("000"): nonce += 1
print(nonce, sha256(f"{block}{nonce}".encode()).hexdigest())
