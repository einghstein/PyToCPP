def sieve(limit):
    flags = [True] * (limit + 1)
    flags[0:2] = [False, False]
    for i in range(2, int(limit ** 0.5) + 1):
        if flags[i]:
            flags[i * i::i] = [False] * len(range(i * i, limit + 1, i))
    return [i for i, ok in enumerate(flags) if ok]


def factorize(n, primes):
    factors = {}
    for p in primes:
        if p * p > n:
            break
        while n % p == 0:
            factors[p] = factors.get(p, 0) + 1
            n //= p
    if n > 1:
        factors[n] = factors.get(n, 0) + 1
    return factors


primes = sieve(100000)
print(len(primes), primes[:10], primes[-3:])
print(sum(primes))
twins = [(p, q) for p, q in zip(primes, primes[1:]) if q - p == 2]
print(len(twins), twins[:4], twins[-1])
gap, start = max((q - p, p) for p, q in zip(primes, primes[1:]))
print("largest gap", gap, "after", start)
for n in [1, 2, 360, 97, 1024, 999983, 600851475143]:
    print(n, factorize(n, primes))
