from typing import NamedTuple
class P(NamedTuple):
    x: int
    n: str = "q"
    f: float = 0.5
def mk(i: int) -> P:
    print("mk", i); return P(i)
def cut(p: P, a: int, b: int): return p[a:b]
p = P(1, "a")
t = tuple(p)
print(t, t[:1], [*p], (*p, 2), tuple(p)[1:], p[:2], p[1:], p[-1:], p[:], p[::-1], mk(3)[:2], cut(p, 0, 2), cut(p, 2, 9), [*p[:2], "z"], p[5:])
a, b = p[:2]; print(a + 1, b.upper(), sum(P(1, "", 2.0)[::2]))
for q in [P(1), P(2, "b")]: print(*q[:2], q[1:] == ("b", 0.5))
