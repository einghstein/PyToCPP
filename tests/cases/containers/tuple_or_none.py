import json
from collections import Counter, defaultdict


def pick(n):
    if n > 0:
        return n, n + 1
    return None


def show(label, f):
    try:
        print(label, "->", f())
    except Exception as e:
        print(label, "!!", type(e).__name__, e)


for v in (pick(1), pick(0)):
    print("value", v, str(v), [v], {v: 1}, {v}, (v, 2), hash(v) == hash(pick(1)))
    show("len", lambda: len(v))
    show("index", lambda: v[1])
    show("slice", lambda: v[:1])
    show("add", lambda: v + (9,))
    show("mul", lambda: v * 2)
    show("lt", lambda: v < (5, 5))
    show("eq", lambda: (v == (1, 2), v != (1, 2), v == None, v == pick(1), v in [(1, 2)], v in (None, 3)))
    show("iter", lambda: [x for x in v])
    show("in", lambda: 1 in v)
    show("list", lambda: list(v))
    show("sum", lambda: sum(v))
    show("max", lambda: max(v))
    show("sorted", lambda: sorted(v, reverse=True))
    show("zip", lambda: list(zip(v, "ab")))
    show("enum", lambda: list(enumerate(v)))
    show("json", lambda: json.dumps({"p": v}))
    show("isinstance", lambda: (isinstance(v, tuple), v is None, type(v).__name__))
    show("bool", lambda: "yes" if v else "no")
    show("or", lambda: v or (0, 0))
    show("and", lambda: v and v[0])
    show("count", lambda: v.count(1))
    show("format", lambda: "{} {!r} %s".format(v, v) % (v,))
    show("join", lambda: ",".join(str(x) for x in v))
    show("tuple", lambda: tuple(v))
    show("set", lambda: sorted(set(v)))
    match v:
        case (a, b):
            print("pair", a, b)
        case None:
            print("none")

table = defaultdict(list)
for i in range(-1, 3):
    table[pick(i)].append(i)
print(dict(table), Counter(pick(i) for i in range(3)))
show("sort", lambda: sorted([pick(2), pick(0), pick(1)]))
show("sort key", lambda: sorted([pick(2), pick(0), pick(1)], key=lambda t: t or (0, 0)))
show("min", lambda: min(filter(None, [pick(2), pick(0), pick(1)])))
cache = {}
key = pick(3)
cache[key] = "three"
cache[None] = "nothing"
print(cache, cache[(3, 4)], cache[pick(0)], (3, 4) in cache, pick(8) in cache)
x = pick(1)
y = x
print(x is not None, y is None)
x += (5,)
print(x, y)
