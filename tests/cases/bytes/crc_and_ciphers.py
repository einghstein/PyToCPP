"""Checksums and toy ciphers: byte arithmetic in tight loops."""


def make_crc_table() -> list[int]:
    table = []
    for n in range(256):
        c = n
        for _ in range(8):
            c = 0xEDB88320 ^ (c >> 1) if c & 1 else c >> 1
        table.append(c)
    return table


CRC_TABLE = make_crc_table()


def crc32(data: bytes, crc: int = 0) -> int:
    crc ^= 0xFFFFFFFF
    for byte in data:
        crc = CRC_TABLE[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF


def adler32(data):
    a, b = 1, 0
    for byte in data:
        a = (a + byte) % 65521
        b = (b + a) % 65521
    return b << 16 | a


def rc4(key: bytes, data: bytes) -> bytes:
    state = bytearray(range(256))
    j = 0
    for i in range(256):
        j = (j + state[i] + key[i % len(key)]) % 256
        state[i], state[j] = state[j], state[i]
    out = bytearray(len(data))
    i = j = 0
    for n, byte in enumerate(data):
        i = (i + 1) % 256
        j = (j + state[i]) % 256
        state[i], state[j] = state[j], state[i]
        out[n] = byte ^ state[(state[i] + state[j]) % 256]
    return bytes(out)


def xor(data, key):
    return bytes(d ^ k for d, k in zip(data, key * (len(data) // len(key) + 1)))


def caesar(text: bytes, shift: int) -> bytes:
    lower = b"abcdefghijklmnopqrstuvwxyz"
    table = bytes.maketrans(lower + lower.upper(), lower[shift:] + lower[:shift]
                            + lower.upper()[shift:] + lower.upper()[:shift])
    return text.translate(table)


B64 = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def b64encode(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 3):
        group = data[i:i + 3]
        n = int.from_bytes(group + b"\0" * (3 - len(group)), "big")
        for shift in (18, 12, 6, 0):
            out.append(B64[n >> shift & 63])
        if len(group) < 3:
            out[len(group) - 3:] = b"=" * (3 - len(group))
    return bytes(out)


def b64decode(text: bytes) -> bytes:
    values = {c: i for i, c in enumerate(B64)}
    out = b""
    for i in range(0, len(text), 4):
        quad = text[i:i + 4].rstrip(b"=")
        n = 0
        for c in quad:
            n = n << 6 | values[c]
        n <<= 6 * (4 - len(quad))
        out += n.to_bytes(3, "big")[:len(quad) - 1]
    return out


message = b"The quick brown fox jumps over the lazy dog"
print(hex(crc32(message)), hex(adler32(message)), crc32(b""), crc32(b"b", crc32(b"a")) == crc32(b"ab"))
secret = rc4(b"Key", b"Plaintext")
print(secret.hex(), rc4(b"Key", secret))
print(xor(message, b"k3y")[:10], xor(xor(message, b"k3y"), b"k3y") == message)
print(caesar(message, 13).decode(), caesar(caesar(message, 13), 13) == message)
for size in range(5):
    code = b64encode(message[:size])
    print(size, code, b64decode(code))
print(b64encode(bytes(range(0, 256, 5))).decode("ascii"))
blob = bytes(i * 7 % 256 for i in range(200_000))
print(crc32(blob), adler32(blob), len(rc4(b"\x01\x02", blob)), rc4(b"\x01\x02", blob)[-4:].hex(" "))
