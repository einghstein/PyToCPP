# dynamic-ish code
def show(x):
    print(type(x).__name__, x)

stuff = [1, "two", 3.0, None, True, [4], (5,), {"k": 6}, {7}]
for s in stuff:
    show(s)

def describe(v):
    match v:
        case bool(): return "bool"
        case int(n) if n > 10: return "big"
        case int() | float(): return "num"
        case str(s): return "str:" + s
        case [x]: return f"one {x}"
        case [x, y, *rest]: return f"many {x} {y} {rest}"
        case {"type": "p", "x": x, **kw}: return f"p {x} {kw}"
        case None: return "none"
        case _: return "other"
for v in [True, 50, 2.5, "a", [1], (1,2,3,4), {"type": "p", "x": 1, "y": 2}, None, {1}]:
    print(describe(v))

config = {"name": "srv", "port": 80, "debug": False, "tags": ["a"], "limits": {"cpu": 1.5}}
for k, v in config.items():
    print(f"{k}={v!r}")
config["port"] += 1
config["tags"].append("b")
config["limits"]["cpu"] *= 2
config["name"] = config["name"].upper()
print(config)

def total(*args, scale=1, **opts):
    return sum(args) * scale, sorted(opts)
print(total(1,2,3), total(*[1,2], scale=10), total(1.5, **{"scale": 2, "z": 1, "a": 2}))

def kw(a, b=2, *, c=3, **rest):
    return f"{a} {b} {c} {rest}"
args = (1,)
opts = {"c": 9, "d": 10}
print(kw(*args, **opts), kw(b=1, a=2))

result = None
for i in range(5):
    if result is None: result = i
    else: result += i
print(result)
val = "10"
val = int(val) + 1
print(val)
mixed = [3, 1.5, 2]
mixed.sort()
print(mixed, sum(mixed), max(mixed), min(mixed, key=lambda v: -v))
def maybe(n):
    if n > 0: return n
    if n < 0: return "neg"
for n in (1, -1, 0):
    print(maybe(n))
acc = []
acc += "ab"
acc += [1]
acc.extend(range(2))
acc.insert(0, None)
acc.remove("a")
print(acc, acc.index(1), len(acc))
ops = {"+": lambda a,b: a+b, "-": lambda a,b: a-b, "max": max, "pow": pow}
for name, fn in ops.items():
    print(name, fn(7, 2), end=";")
print()
