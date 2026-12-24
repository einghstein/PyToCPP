from collections import defaultdict, Counter
class Env:
    def __getitem__(self, k): return f"<{k}>"
d = {"a": 1, "b": 2}; m = {"x": [1, 2], "y": {"k": "v"}, "n": 2.5}; dd = defaultdict(int, z=4); c = Counter("aab")
print("{a}-{b:>3}|{a!r:<4}|{{}}".format_map(d), "{x[1]} {y[k]} {n:.2f}".format_map(m), "{z} {q}".format_map(dd), dict(dd), "{a}{zz}".format_map(c), "{hello} {x}".format_map(Env()))
for bad in ("{c}", "{}", "{0}", "{a"):
    try: print(bad.format_map(d))
    except (KeyError, ValueError) as e: print(type(e).__name__, e)
