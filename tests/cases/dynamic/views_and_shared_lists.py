import sys
from collections import Counter, OrderedDict, defaultdict, deque

def mixed(a, b):
    return [a & b, a | b, a - b, a ^ b]

d1 = {3: "x", 11: "y", 19: "z", 4: "w"}
d2 = {19: "z", 3: "q", 27: "k"}
for x, y in [(d1.keys(), d2.keys()), (d1.keys(), {3, 4}), ({3, 4}, d1.keys()), (d1.items(), d2.items()), (d1.items(), {(3, "x"), (1, 2)}), ({1, 3}, {3, 5})]:
    print([sorted(r, key=str) for r in mixed(x, y)], sorted(x, key=str) == sorted(y, key=str))
print([list(r) for r in mixed(d1.keys(), d2.keys())])
bad = {1: [1], 2: [2]}
things = [bad.items(), 5]
print(things[0] & {(1, 2)} if things[1] else None)
try:
    print(things[0] | {1})
except TypeError as e:
    print(e)
anything = [sys.argv, {"a": 1}, {1, 2}, frozenset([1, 2]), [5, 1, 4], ("t", 1), deque([1, 2]), Counter("abca"), defaultdict(list), OrderedDict(a=1), None]
argv = anything[0]
print(argv.count("nope"), len(argv + ["x"]), len(argv * 2), argv.copy() == argv)
argv.append("zz")
argv += ["yy"]
print(sys.argv[-2:], len(sys.argv))
argv.sort(key=len)
print(sys.argv[:2])
xs = anything[4]
xs.sort(reverse=True)
xs.insert(1, "mid")
xs.extend((7, 8))
print(xs, xs.index("mid"), xs * 2, xs + [1])
try:
    xs.sort()
except TypeError as e:
    print(e, len(xs))
for bad_call in (lambda: xs.append(), lambda: xs.nope(), lambda: xs + 1, lambda: anything[2].add([1]), lambda: anything[1].pop("zz")):
    try:
        print(bad_call())
    except (TypeError, AttributeError, KeyError) as e:
        print(type(e).__name__, e)
s = anything[2]
s |= {9}
s -= {1}
s.update([4], (5, 6))
print(sorted(s), sorted(anything[2]), anything[3] | {7}, anything[7].most_common(1), s.issuperset({9}))
e1, e2 = {3: 1, 11: 2, 19: 3}, {27: 4, 11: 2, 3: 9}
print(list(e1.items() ^ e2.items()), list(e1.keys() ^ e2.keys()), list(e1.items() & e2.items()), list(e1.keys() & [27, 19, 3]))
print(list(mixed(e1.items(), e2.items())[3]), list(mixed(e2.items(), e1.items())[1]))
for wrong in (lambda: things[0] & things[1], lambda: things[1] | things[0], lambda: things[0] + things[0]):
    try:
        print(wrong())
    except TypeError as e:
        print(e)
