from dataclasses import dataclass
from typing import ClassVar
@dataclass
class P:
    x: int = 0
    unit: ClassVar[str] = "m"
    seen: ClassVar[int] = 0
    def __post_init__(self):
        P.seen += 1
        self.seen_at = P.seen
p = P(); q = P(3)
p.unit = "km"
P.unit = "cm"
print(p, q, p.unit, q.unit, P.unit, P.seen, q.seen, q.seen_at)
class A:
    v = 1
    def set(self, v): self.v = v
    def incr(self):
        self.v += 1
        return self.v
class B(A):
    v = 10
    def incr(self):
        r = super().incr()
        return r * 2
class C(A): pass
a, b, c = A(), B(), C()
print(a.incr(), b.incr(), c.incr(), A.v, B.v, C.v)
A.v = 50; B.v = 60
n = [A(), B(), C(), a, b, c]
print([z.v for z in n], [z.incr() for z in n])
C.v = 70
print([z.v for z in [*n, C(), B(), A()]])
for z in n: z.set(0)
print([z.v for z in n])
@dataclass
class D:
    x: int = 1
