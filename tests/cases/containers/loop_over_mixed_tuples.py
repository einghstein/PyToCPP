def f(*a): return len(a)
for args in ((1,), (1, "a"), (2, 3, 4)):
    print(args, f(*args))
for args in [(1,), (1, "a"), (2, 3, 4)]:
    print(args, f(*args))
cases = ((), (1,), ("x", 2))
for c in cases:
    print(c, f(*c))


for a in (None, "x", ""): print(repr(a))
for b in (1, True, 2): print(b)
for c in (1, 2.5): print(c, c / 2)
for d in ("a", None, "b"):
    if d is not None: print(d.upper())
print([x or "-" for x in (None, "q")], [y for y in (1, None)])
for i, e in enumerate((None, "z")): print(i, e)
for t in ((1, None), (2, "b")): print(t)
for n in (None, None): print(n)
def f(names):
    for s in (None, *names): print(s)
f(["k"])
