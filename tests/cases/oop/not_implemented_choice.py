class M:
    def __init__(self, c): self.c = c
    def __add__(self, o): return M(self.c + o.c) if isinstance(o, M) else M(self.c + o) if isinstance(o, int) else NotImplemented
    __radd__ = __add__
    def __lt__(self, o): return NotImplemented if not isinstance(o, M) else self.c < o.c
    def __eq__(self, o): return self.c == o.c if isinstance(o, M) else NotImplemented
    def __repr__(self): return f"M({self.c})"
print(M(1) + M(2), M(1) + 4, 4 + M(1), M(1) < M(2), M(1) == M(1), M(1) == "x", M(1) != 3, sum([M(1), M(5)], M(0)), sorted([M(3), M(1)]))
for f in (lambda: M(1) + "s", lambda: M(1) < 3, lambda: "s" + M(1)):
    try: print(f())
    except TypeError as e: print("TypeError", e)
