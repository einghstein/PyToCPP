a = {1, 2, 3, 4, 5}
b = {4, 5, 6, 7}
print(sorted(a | b), sorted(a & b), sorted(a - b), sorted(b - a), sorted(a ^ b))
print(a.issubset(b), {4, 5} <= b, a > {1, 2}, a >= a, a > a, a.isdisjoint({9}))
a.add(3)
a.add(10)
a.discard(99)
a.remove(1)
print(a, len(a), 10 in a, 1 in a)
try:
    a.remove(1)
except KeyError as e:
    print("KeyError", e)
a &= {2, 3, 4, 10, 11}
print(a)
a -= {10}
a ^= {2, 20}
print(sorted(a))
words = "the cat sat on the mat with the hat".split()
unique = set(words)
print(len(words), len(unique), sorted(unique))
seen, dups = set(), []
for w in words:
    if w in seen and w not in dups:
        dups.append(w)
    seen.add(w)
print(dups)
fs = frozenset([1, 2])
index = {fs: "pair", frozenset(): "empty"}
print(index[frozenset([2, 1])], index[frozenset()], set() == set(), {1, 2} == {2, 1})
print(sorted(set("mississippi")), sorted(a.union([100], (200,))))
