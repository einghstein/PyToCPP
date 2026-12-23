values = [
    0.1, 0.2, 0.1 + 0.2, 1.0, -1.0, 100.0, 1e15, 1e16, 1e17, 123456789012345680.0,
    1e-4, 1e-5, 0.00012345, 1.5e-7, 3.141592653589793, 2.5, 1 / 3, 2 / 3, 1e100, 1.7976931348623157e308,
    5e-324, 2.2250738585072014e-308, 0.0, -0.0, 1e22, 1e23, 9007199254740993.0, 4.35, 0.3,
]
for v in values:
    print(v, repr(v), str(-v))

inf = float("inf")
nan = float("nan")
print(inf, -inf, nan, inf - inf, inf + 1, -inf < inf)
print(nan == nan, nan != nan, nan < 1.0, inf == inf)
print(float("1e3"), float("  -2.5 "), float("1_000.5"), float(".5"), float("5."))
print(int(3.99), int(-3.99), int(1e10), round(2.5), round(3.5), round(-2.5), round(2.675, 2))
print(round(1234.5678, 2), round(1234.5678, -2), round(1234.5678, 0), round(1234, -2), round(1250, -2))
print([0.5, 1.0, 1e300 * 1e10], (0.1,), {1.5: 2.5})
print(1e3, 12345.678e-2, 1_000_000.0)
print((0.1).is_integer(), (4.0).is_integer(), 0.75.as_integer_ratio())
print(float(7), float(True), 3 + 0.0, 3 * 1.0)
print(sum([0.1] * 10), 0.1 * 3, 0.7 + 0.1, 0.8 - 0.1)
print(max(1, 1.0), min(1.0, 1), max(2.5, 2), 1 == 1.0, hash(1) == hash(1.0))
