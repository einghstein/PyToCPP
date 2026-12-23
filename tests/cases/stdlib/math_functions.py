import math

for x in [0.5, 1.0, 2.0, 10.0]:
    print(x, math.sqrt(x), math.log(x), math.exp(x), math.log2(x), math.log10(x))
print(math.pi, math.e, math.tau, math.inf, -math.inf, math.nan)
print([math.floor(v) for v in [2.5, -2.5, 7.0]], [math.ceil(v) for v in [2.5, -2.5, 7.0]])
print(math.trunc(-3.7), round(2.5), round(3.5), round(-1.5), round(2.675, 2), round(1234, -2))
print(math.isqrt(10 ** 12 + 5), math.gcd(48, 180, 66), math.lcm(4, 6, 10), math.gcd(), math.gcd(0, 0))
print(math.factorial(18), math.comb(30, 15), math.perm(10, 3), math.comb(3, 5))
print(math.prod([1, 2, 3, 4]), math.prod([], start=7), math.fsum([0.1] * 10), sum([0.1] * 10))
print(math.hypot(3, 4), math.dist((0, 0, 0), (1, 2, 2)), math.copysign(3, -0.0), math.fabs(-2))
print(math.isclose(0.1 + 0.2, 0.3), math.isnan(math.nan), math.isinf(1e308 * 10))
print(math.sin(math.pi / 6), math.cos(0), math.atan2(1, -1), math.degrees(math.pi), math.radians(90))
print(math.fmod(-7, 3), -7 % 3, divmod(-7.5, 2), math.modf(-2.25), math.pow(2, 10), 2 ** -2)
for bad in (-1.0, 0.0):
    try:
        math.log(bad)
    except ValueError:
        print("domain error for", bad)
