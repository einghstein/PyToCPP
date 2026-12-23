"""bytes in json, random, copy, functools, itertools, threads and hashing."""
import copy
import json
import os
import random
from functools import lru_cache, reduce
from itertools import chain, groupby

print(json.loads(b'{"a": [1, "\xc3\xa9"]}'), json.loads(bytearray(b"[1]")))
print(json.loads("[1, 2]".encode("utf-16")), json.loads(b"\xef\xbb\xbf[3]"))
try:
    json.dumps({"k": b"x"})
except TypeError as e:
    print(e)
random.seed(42)
print(random.randbytes(7), random.randbytes(0), random.Random(1).randbytes(4).hex())
print(random.choice(b"abc"), sorted(random.sample(b"abcdef", 3))[0] >= 97, len(os.urandom(300)))
box = [bytearray(b"ab"), b"cd"]
shallow, deep = copy.copy(box), copy.deepcopy(box)
box[0] += b"!"
print(shallow, deep)


@lru_cache(maxsize=None)
def digest(data: bytes) -> int:
    return reduce(lambda h, c: (h * 31 + c) % 1000003, data, 7)


print(digest(b"hello"), digest(b"hello"), digest.cache_info().hits)
print([(k, len(list(g))) for k, g in groupby(b"aabccc")], list(chain(b"ab", bytearray(b"c"))))
print(hash(b"abc") == hash(bytes([97, 98, 99])), len({b"abc", bytes([97, 98, 99])}))
