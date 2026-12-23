# flags: --bigint
def digit_sum(n):
    return sum(int(ch) for ch in str(abs(n)))


def digital_root(n):
    while n >= 10:
        n = digit_sum(n)
    return n


print(digit_sum(2 ** 1000), digital_root(2 ** 1000))
factorial = 1
for i in range(1, 101):
    factorial *= i
print(digit_sum(factorial))
best = max((digit_sum(a ** b), a, b) for a in range(90, 100) for b in range(90, 100))
print(best)
power = 1
for i in range(60, 75):
    power = 3 ** i
    print(i, power, digit_sum(power))
print(int("123456789" * 8) * 987654321987654321)
print(sum(10 ** i for i in range(40)), str(7 ** 100)[::-1])
print(f"{2 ** 80:,}", f"{-(10 ** 25):030d}", int("-" + "9" * 30) + 1)
