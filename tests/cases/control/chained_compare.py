def mid(x):
    print("  eval mid", x)
    return x


print(1 < mid(5) < 10)
print(10 < mid(5) < mid(20))
print(mid(1) <= mid(1) < mid(0) < mid(100))
a, b, c = 3, 3, 4
print(a == b == c, a == b < c, a <= b <= c, c > b == a, a != b != a)
print(0 <= -1 < 10, "a" < "b" < "c", "abc" < "abd" <= "abd")
print([1, 2] < [1, 3] < [2], (1, "a") < (1, "b"), [] < [0], (1, 2) < (1, 2, 0))
for x in range(-2, 13, 3):
    if 0 <= x < 5:
        band = "low"
    elif 5 <= x < 10:
        band = "high"
    else:
        band = "out"
    print(x, band)
print(1 in [1, 2] in [[1, 2]], 2 not in [1] == False)
print(None is None is None, 1 < 2 > 0)
