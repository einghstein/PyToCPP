class K:
    def __init__(self, n):
        self.n = n

    def __hash__(self):
        return self.n

    def __eq__(self, other):
        print("eq", self.n, other.n)
        return self.n == other.n


a, b = K(1), K(1)
d = {a: 1}
print("dict", d[a], d[b], a in d)
t = (a, 5)
dt = {t: 2}
print("tuple key", dt[(a, 5)], dt[(b, 5)])
print("list", a in [a], [a, b].index(a), [a].count(a), [a] == [a], (a, 1) == (a, 1), {a} == {a})
s = {a}
print("set", a in s, len(s | {a}))
xs = [K(0), a]
xs.remove(a)
print(len(xs), a == a)
