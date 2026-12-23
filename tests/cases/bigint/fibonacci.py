# flags: --bigint
def fib(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def fib_pair(n):
    if n == 0:
        return 0, 1
    a, b = fib_pair(n // 2)
    c = a * (2 * b - a)
    d = a * a + b * b
    return (d, c + d) if n % 2 else (c, d)


big = fib(1000)
print(big)
print(len(str(big)), big == fib_pair(1000)[0], big % 10 ** 12)
for n in [90, 93, 94, 200]:
    print(n, fib(n), fib_pair(n))
print(fib(300) * fib(300) - fib(299) * fib(301))
print(-big // 7, -big % 7, divmod(big, -13))
print(big > 2 ** 690, big < 2 ** 700, big.bit_length(), hex(fib(150)))
