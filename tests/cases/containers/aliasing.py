a = [1, 2, 3]
b = a
c = a[:]
b.append(4)
print(a, b, c, a is b, a is c, a == b, a == c)
a += [5]
print(b)
a = a + [6]
print(a, b, a is b)

grid_bad = [[0] * 3] * 3
grid_bad[0][0] = 1
print(grid_bad)
grid_ok = [[0] * 3 for _ in range(3)]
grid_ok[0][0] = 1
print(grid_ok)


def modify(lst, d):
    lst.append("x")
    lst = ["new"]
    d["k"] = lst
    d = {}
    return lst, d


items, mapping = [], {}
print(modify(items, mapping))
print(items, mapping)

t = ([1], [2])
t[0].append(10)
print(t)
s = {1, 2}
s2 = s
s |= {3}
print(sorted(s2))
d1 = {"a": [1]}
d2 = dict(d1)
d2["a"].append(2)
d2["b"] = []
print(d1, d2)
