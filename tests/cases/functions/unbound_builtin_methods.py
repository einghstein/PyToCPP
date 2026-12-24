f = {"upper": str.upper, "len": len, "strip": str.strip}
print([g(" ab ") for g in f.values()], f["upper"].__name__)
print(list(map(str.split, ["a b", "c"])), sorted(["b", "A"], key=str.lower), list(map(str.replace, ["aa"], ["a"], ["b"])))
def run(fn, x): return fn(x)
print(run(str.title, "ab cd"), run(list.copy, [1, 2]), run(int, "5"))
steps = [str.strip, str.lower, lambda s: s.replace(" ", "_")]
name = "  My File  "
for s in steps: name = s(name)
print(name)
try: f["upper"](5)
except TypeError as e: print("TypeError")
print(list(map(dict.keys, [{1: 2}]))[0], max([[1], [2, 3]], key=len), run(set.pop, {9}))
g = str.join; print(g("-", ["a", "b"]))
