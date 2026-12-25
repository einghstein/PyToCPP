"""`a or b` and `a if c else b` with lists of different types."""
import sys


def a(flag, items):
    got = "a b".split() if flag else list(items)
    got.append("s")
    return got


def b(args):
    got = sys.argv[1:]
    got.append(args)
    return got


def c(args):
    if args is None:
        got = sys.argv[1:]
    else:
        got = list(args)
    got.append("x")
    return got


def d(args):
    got = "k v".split()
    got.append(args)
    return got


print(a(True, [1]), a(False, [1]), b(5), c(None), c([1, "x"]), d(3))
pick = sys.argv[1:] or [1, "z"]
pick.append(2)
print(pick)
values = {"a": 1}
keys = sorted(values) if len(values) > 1 else list(values.items())
print(keys)
nested = [s.split() for s in ["a b"]] if values else [[1]]
nested[0].append(5)
print(nested)
halves = [int(x) for x in "1 2".split()] if values else [0.5]
parts = "a,b".split(",", 1) if values else ["x", None]
parts.append(None)
print(halves, parts)
