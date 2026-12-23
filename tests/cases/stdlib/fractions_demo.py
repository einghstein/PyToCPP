from fractions import Fraction

a = Fraction(1, 3)
b = Fraction(5, 12)
print(a + b, a - b, a * b, a / b, -a, abs(a - b))
print(Fraction(6, 4), Fraction(-6, -4), Fraction(3, -9), Fraction(7), Fraction("3/7"), Fraction("0.125"))
print(a < b, a == Fraction(2, 6), a + 1, 2 * b, b - 2, b ** 2, b // a, b % a)
print(a.numerator, a.denominator, float(b), int(Fraction(-7, 2)), repr(a))
print(Fraction(0.5), Fraction(3.25), Fraction(314159, 100000).limit_denominator(100))


def harmonic(n: int) -> Fraction:
    total = Fraction(0)
    for i in range(1, n + 1):
        total += Fraction(1, i)
    return total


for n in [1, 2, 5, 10, 20]:
    print(n, harmonic(n), round(float(harmonic(n)), 8))
egyptian: list[Fraction] = []
rest = Fraction(5, 7)
d = 2
while rest:
    if Fraction(1, d) <= rest:
        egyptian.append(Fraction(1, d))
        rest -= Fraction(1, d)
    d += 1
print(" + ".join(str(f) for f in egyptian), sum(egyptian))
try:
    Fraction(1, 0)
except ZeroDivisionError:
    print("zero denominator")
