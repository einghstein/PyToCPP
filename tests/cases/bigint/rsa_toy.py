# flags: --bigint
def egcd(a: int, b: int) -> tuple[int, int, int]:
    if b == 0:
        return a, 1, 0
    g, x, y = egcd(b, a % b)
    return g, y, x - (a // b) * y


def modpow(base: int, exp: int, mod: int) -> int:
    result = 1
    base %= mod
    while exp:
        if exp & 1:
            result = result * base % mod
        base = base * base % mod
        exp >>= 1
    return result


p: int = 2 ** 89 - 1
q: int = 2 ** 107 - 1
n: int = p * q
phi: int = (p - 1) * (q - 1)
e: int = 65537
g, x, _ = egcd(e, phi)
d: int = x % phi
print(n)
print(g, d * e % phi)
message: str = "attack at dawn"
m: int = int.from_bytes(message.encode(), "big")
c: int = modpow(m, e, n)
back: int = modpow(c, d, n)
print(m)
print(c)
print(back == m, back.to_bytes((back.bit_length() + 7) // 8, "big").decode())
print(pow(c, d, n) == m, modpow(3, 10 ** 18, 1000000007), pow(e, -1, phi) == d)
