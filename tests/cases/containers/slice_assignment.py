a = list(range(10))
print(a[2:8:2], a[::-1], a[8:2:-2], a[-3:], a[:-3], a[100:], a[-100:2], a[5:5])
a[2:5] = [20, 30]
print(a, len(a))
a[1:1] = [7, 7, 7]
print(a)
a[-2:] = []
print(a)
a[::2] = [0] * len(a[::2])
print(a)
a[len(a):] = range(3)
print(a)
del a[::3]
print(a)
del a[1:4]
print(a)
try:
    a[::2] = [1]
except ValueError as e:
    print("ValueError:", e)
b = a
b[:] = [9, 8, 7]
print(a, b is a)
s = "abcdefg"
print(s[::2], s[::-1], s[5:1:-1], s[-2], s[2:-2], repr(s[4:2]))
t = (1, 2, 3, 4, 5)
print(t[1:4], t[::-2])
a[1:2] = a
print(a)
