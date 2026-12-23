# Floor division and modulo with every combination of signs.
pairs = [(7, 2), (-7, 2), (7, -2), (-7, -2), (6, 3), (-6, 3), (0, 5), (1, 10), (-1, 10)]
for a, b in pairs:
    q = a // b
    r = a % b
    print(a, b, q, r, q * b + r == a, divmod(a, b))

print(7.5 // 2, -7.5 // 2, 7.5 % 2, -7.5 % 2, 7.5 % -2)
print(-0.0 // 1, 0.0 % -3, 5 % 3.0, -5 % 3.0)
print(divmod(-7.5, 2), divmod(10, 0.3))
print(7 / 2, -7 / 2, 6 / 3, 1 / 3)
print(2 ** 10, 2 ** 0, (-2) ** 3, -2 ** 2, 2 ** -1, 0 ** 0)
print(2.0 ** 3, 9 ** 0.5, 10 ** -2)
x = 17
x //= -5
print(x)
x %= 3
print(x)
x **= 3
print(x)
for shift in range(4):
    print(-9 >> shift, 9 >> shift, -9 << shift)
