from typing import NamedTuple
class P(NamedTuple):
    x: int
    y: int = 0
class Q(P):
    def norm(self): return self.x + self.y
q = Q(1, 2); print(q.norm(), q)
class M_:
    def __init__(self, **kw): pass
class N:
    def __init__(self, n=0): self.n = n
class M2:
    def __init__(self, n=0): super().__init__(n); self.m = 1
class K(M2, N): pass
print(K(n=4).n)
