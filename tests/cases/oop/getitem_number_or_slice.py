class A:
    def __init__(self, xs): self.xs = list(xs)
    def __getitem__(self, i): return self.xs[i]
    def __len__(self): return len(self.xs)
class B:
    def __init__(self, xs: list[int]): self.xs = xs
    def __getitem__(self, i):
        if isinstance(i, slice): return B(self.xs[i])
        return self.xs[i]
    def __repr__(self): return f"B{self.xs}"
class T:
    def __init__(self, s: str): self.s = s
    def __getitem__(self, i): return self.s[i]
class P:
    def __init__(self): self.v = (1, 2, 3)
    def __getitem__(self, i): return self.v[i]
a, b, t, p = A("abc"), B([1, 2, 3]), T("hello"), P()
print(a[0], a[1:], a[-1], list(a), b[0], b[1:], b[::-1], t[1], t[1:3], p[0], p[:2], sum(p[1:]), "".join(a[::-1]).upper())
for bad in (lambda: a[9], lambda: t[9], lambda: p[7], lambda: a["x"]):
    try: print(bad())
    except (IndexError, TypeError) as e: print(type(e).__name__, e)
