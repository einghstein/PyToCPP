from collections import namedtuple

Pt = namedtuple("Point", "x y")
Same = namedtuple("Same", ["a", "b"], defaults=[5])
p = Pt(1, 2)
print(p, Same(1), type(p).__name__, p._replace(y=9), p == (1, 2))
for q in sorted([Pt(3, 1), Pt(1, 7)]):
    print(q)
