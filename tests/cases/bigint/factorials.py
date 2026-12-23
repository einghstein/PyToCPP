# flags: --bigint
import math


def factorial(n: int) -> int:
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result


for n in [0, 5, 20, 21, 25, 50, 100]:
    print(n, factorial(n))
print(factorial(200) == math.factorial(200), len(str(factorial(500))))
zeros: int = 0
value: int = factorial(300)
while value % 10 == 0:
    value //= 10
    zeros += 1
print("trailing zeros", zeros)
print(factorial(30) // factorial(28), factorial(40) % 1000000007)
print(math.comb(100, 50), math.isqrt(10 ** 40), math.gcd(factorial(30), 2 ** 100))
