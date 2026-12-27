"""secrets: random numbers for passwords and keys, from the operating system.  Not here: SystemRandom."""
from __future__ import annotations

import base64
import os
from hmac import compare_digest
from typing import Any, Optional

DEFAULT_ENTROPY = 32


def randbits(k: int) -> int:
    if k < 0:
        raise ValueError("number of bits must be non-negative")
    size = (k + 7) // 8
    data = os.urandom(size)
    result = 0
    for i, byte in enumerate(data):                           # never more than k bits on the way
        result = result << 8 | byte if i else byte >> size * 8 - k
    return result


def randbelow(exclusive_upper_bound: int) -> int:
    if exclusive_upper_bound <= 0:
        raise ValueError("Upper bound must be positive.")
    k = exclusive_upper_bound.bit_length()
    r = randbits(k)
    while r >= exclusive_upper_bound:
        r = randbits(k)
    return r


def choice(seq: Any) -> Any:
    if not len(seq):
        raise IndexError("Cannot choose from an empty sequence")
    return seq[randbelow(len(seq))]


def token_bytes(nbytes: Optional[int] = None) -> bytes:
    return os.urandom(DEFAULT_ENTROPY if nbytes is None else nbytes)


def token_hex(nbytes: Optional[int] = None) -> str:
    return token_bytes(nbytes).hex()


def token_urlsafe(nbytes: Optional[int] = None) -> str:
    return base64.urlsafe_b64encode(token_bytes(nbytes)).rstrip(b"=").decode("ascii")
