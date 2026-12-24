"""Matrix, polynomials, fractions, primes, bit tricks: number-heavy classes."""
from fractions import Fraction
from itertools import accumulate, chain, combinations, permutations, product, takewhile, zip_longest
from math import comb, factorial, gcd, inf, isqrt, prod
import heapq, bisect

class Matrix:
    def __init__(self, rows): self.rows = [list(r) for r in rows]; self.n, self.m = len(self.rows), len(self.rows[0])
    @classmethod
    def identity(cls, n): return cls([[int(i == j) for j in range(n)] for i in range(n)])
    @staticmethod
    def zero(n, m=None): return Matrix([[0] * (m or n) for _ in range(n)])
    def __getitem__(self, ij): return self.rows[ij[0]][ij[1]] if isinstance(ij, tuple) else self.rows[ij]
    def __setitem__(self, ij, v): self.rows[ij[0]][ij[1]] = v
    def __matmul__(self, o): return Matrix([[sum(a * b for a, b in zip(r, c)) for c in zip(*o.rows)] for r in self.rows])
    def __pow__(self, k):
        out, base = Matrix.identity(self.n), self
        while k:
            if k & 1: out = out @ base
            base, k = base @ base, k >> 1
        return out
    def __mul__(self, k): return Matrix([[x * k for x in r] for r in self.rows])
    __rmul__ = __mul__
    def __eq__(self, o): return isinstance(o, Matrix) and self.rows == o.rows
    def __str__(self): return "\n".join(" ".join(f"{x!s:>5}" for x in r) for r in self.rows)
    @property
    def T(self): return Matrix(zip(*self.rows))
    def det(self):
        a = [[Fraction(x) for x in r] for r in self.rows]; d = Fraction(1)
        for i in range(self.n):
            p = next((r for r in range(i, self.n) if a[r][i]), None)
            if p is None: return Fraction(0)
            if p != i: a[i], a[p] = a[p], a[i]; d = -d
            d *= a[i][i]
            for r in range(i + 1, self.n):
                f = a[r][i] / a[i][i]
                a[r] = [x - f * y for x, y in zip(a[r], a[i])]
        return d

class Poly:
    def __init__(self, *c):
        self.c = list(c)
        while len(self.c) > 1 and not self.c[-1]: self.c.pop()
    def __call__(self, x):
        r = 0
        for c in reversed(self.c): r = r * x + c
        return r
    def __add__(self, o): return Poly(*(a + b for a, b in zip_longest(self.c, o.c, fillvalue=0)))
    def __neg__(self): return Poly(*(-c for c in self.c))
    def __sub__(self, o): return self + -o
    def __mul__(self, o):
        out = [0] * (len(self.c) + len(o.c) - 1)
        for (i, a), (j, b) in product(enumerate(self.c), enumerate(o.c)): out[i + j] += a * b
        return Poly(*out)
    def __repr__(self):
        t = [("" if abs(c) == 1 and i else str(abs(c))) + ("x" if i else "") + (f"^{i}" if i > 1 else "") for i, c in enumerate(self.c) if c]
        s = ["-" if c < 0 else "+" for c in self.c if c]
        return " ".join(chain.from_iterable(zip(s[::-1], t[::-1]))).removeprefix("+ ") or "0"
    def diff(self): return Poly(*(i * c for i, c in enumerate(self.c) if i)) if len(self.c) > 1 else Poly(0)

def primes():
    yield 2
    comp, q = {}, 3
    while True:
        if (p := comp.pop(q, None)) is None:
            comp[q * q] = q; yield q
        else:
            x = q + 2 * p
            while x in comp: x += 2 * p
            comp[x] = p
        q += 2

def factor(n):
    out = {}
    for p in takewhile(lambda p: p * p <= n, primes()):
        while n % p == 0: out[p] = out.get(p, 0) + 1; n //= p
    if n > 1: out[n] = 1
    return out

fib = Matrix([[1, 1], [1, 0]])
print((fib ** 40)[0, 1], (fib ** 10).rows, fib ** 0 == Matrix.identity(2)); m = Matrix([[2, 0, 1], [1, 3, 2], [1, 1, 1]])
print(m, m.T, m.det(), 2 * m == m * 2, sep="\n--\n"); m[0, 0] = Fraction(1, 2); print(m.det(), m[0], m[1, 2], Matrix.zero(2, 3))
p, q = Poly(1, -2, 0, 3), Poly(-1, 1)
print(p, "|", q, "|", p + q, "|", p - p, "|", p * q, "|", p.diff(), "|", p(2), p(Fraction(1, 3)), p(0.5))
print({n: factor(n) for n in (360, 97, 1001, 2 ** 20, 999999)}, [x for _, x in zip(range(12), primes())])
print([comb(6, k) for k in range(7)], factorial(18), prod(range(1, 8)), isqrt(10 ** 15), gcd(84, 36, 60), -inf < 3)
print(sum(1 for a in permutations(range(6)) if all(abs(a[i] - a[j]) != j - i for i, j in combinations(range(6), 2))))
print(list(accumulate([3, 1, 4, 1, 5], max)), list(accumulate(range(1, 6), lambda a, b: a * b, initial=1)), bin(0b1011 ^ 0x1F), (37).bit_count(), (1023).bit_length(), ~5 & 0xFF, -17 // 5, -17 % 5, divmod(-17, 5), round(2.5), round(-1.25, 1), 7 ** -2, 1e16, 1 / 3, 0.1 + 0.2, 5e-324, float("nan") != float("nan"))
h = [(w, n) for n, w in {"a": 5, "b": 9, "c": 12, "d": 13, "e": 16, "f": 45}.items()]; heapq.heapify(h)
codes = {n: "" for _, n in h}
while len(h) > 1:
    (w1, a), (w2, b) = heapq.heappop(h), heapq.heappop(h)
    for s in a: codes[s] = "0" + codes[s]
    for s in b: codes[s] = "1" + codes[s]
    heapq.heappush(h, (w1 + w2, a + b))
print(codes, sum(len(c) for c in codes.values())); g = [1, 3, 3, 7]; bisect.insort(g, 4); print(g, bisect.bisect_left(g, 3), bisect.bisect(g, 3))
