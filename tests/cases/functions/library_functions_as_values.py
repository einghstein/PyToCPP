import math, hashlib, json, random
fs = [hashlib.md5, hashlib.sha1]
for f in fs: print(f().hexdigest(), f(b"a").hexdigest(), f.__name__)
table = {"sqrt": math.sqrt, "floor": math.floor}
for n, g in table.items(): print(n, g(9.5), g.__name__)
def attempt(f):
    try: print(f())
    except Exception as e: print(type(e).__name__, e)
k = math.gcd; print(k(4, 6))
d = json.dumps; print(d([1, 2]), d({"a": None}))
def run(f, *a): return f(*a)
print(run(math.hypot, 3, 4), run(len, [1, 2]), run(abs, -3), run(json.loads, "[1]"))
print(hashlib.sha256.__name__, math.sqrt.__name__, max.__name__, len.__name__)
def pick(name): return {"gcd": math.gcd, "lcm": math.lcm}[name]
print(pick("gcd")(12, 18, 9), pick("lcm")(2, 3, 7), pick("gcd")())
ops = [max, min, sum, len]
print([op([3, 1, 2]) for op in ops], [op.__name__ for op in ops])
r = random.Random(1).randint; print(r(1, 6), r(1, 6))
attempt(lambda: pick("gcd")("a"))
