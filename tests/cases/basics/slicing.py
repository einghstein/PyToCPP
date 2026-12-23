xs = list(range(10))
print(xs[2:5], xs[:3], xs[7:], xs[:], xs[::2], xs[1::3], xs[::-1], xs[8:2:-2])
print(xs[-3:], xs[:-3], xs[-5:-2], xs[100:], xs[:100], xs[5:2], xs[-100:3])
print(xs[None:4], xs[4:None], xs[::-3], xs[-1:-8:-3])
s = "abcdefghij"
print(s[2:5], s[::-1], s[-3:], s[:-3], s[::3], s[8:2:-2], repr(s[5:2]))
t = tuple(xs)
print(t[1:4], t[::-4], t[5:5])
ys = xs[:]
ys[2:5] = [20, 30]
print(ys, len(ys))
ys[1:1] = [100, 101, 102]
print(ys)
ys[::2] = [0] * len(ys[::2])
print(ys)
del ys[1:4]
print(ys)
del ys[::3]
print(ys)
ys[:] = []
print(ys, xs)
a = [1, 2, 3, 4]
a[1:3] = a[1:3][::-1]
print(a)
a[len(a):] = [9, 9]
print(a)
i = 3
print(s[i], s[i - 5], s[-i], xs[i:i + 2], xs[~0], xs[~i])
sl = slice(1, 8, 3)
print(xs[sl], s[sl], sl.start, sl.stop, sl.step)
r = range(0, 20, 3)
print(r[2], r[-1], list(r[1:4]), len(r), 9 in r, 10 in r, r)
