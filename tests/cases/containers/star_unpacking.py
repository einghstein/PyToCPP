first, *rest = [1, 2, 3, 4]
print(first, rest)
*init, last = "hello"
print(init, last)
a, *mid, z = range(8)
print(a, mid, z)
x, *empty, y = (1, 2)
print(x, empty, y)
(p, q), *r = [(1, 2), (3, 4), (5, 6)]
print(p, q, r)
lst = [1, 2]
tup = (3, 4)
print([*lst, *tup, *"ab"], (*lst, 0, *tup), sorted({*lst, *tup, 1}))
d1 = {"a": 1, "b": 2}
d2 = {"b": 3, "c": 4}
print({**d1, **d2}, {**d2, **d1}, {**d1, "a": 0})
print(*lst, *tup, sep="-")


def total(a, b, c=0, *more):
    return a, b, c, more


print(total(*lst))
print(total(*lst, *tup, 5))
try:
    a, b = [1, 2, 3]
except ValueError as e:
    print(e)
try:
    a, b, c = [1]
except ValueError as e:
    print(e)
try:
    a, b, *c = [1]
except ValueError as e:
    print(e)
for head, *tail in [[1], [2, 3], [4, 5, 6]]:
    print(head, tail)
i, v = 0, [10, 20, 30]
i, v[i] = 2, 99
print(i, v)
