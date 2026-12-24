import copy
class Base:
    def __init__(self, v): self.v = v
class R(Base):
    def __repr__(self): return f"R({self.v})"
    def __len__(self): return 3
    def __add__(self, o): return R(self.v + o.v)
    def __eq__(self, o): return isinstance(o, Base) and self.v == o.v
    def __hash__(self): return 1
    def __getitem__(self, i): return i * 2
class Q(Base):
    def __repr__(self): return f"Q({self.v})"
    def __len__(self): return 4
    def __sub__(self, o): return Q(self.v - o.v)
    def __eq__(self, o): return False
    def __hash__(self): return 2
    def __neg__(self): return Q(-self.v)
    def __iter__(self): return iter([self.v])
    def __contains__(self, x): return x == self.v
    def __call__(self, z): return z + self.v
class D(R, Q): pass
class E(Q, R): pass
class F(D):
    def __repr__(self): return "F" + super().__repr__()
d, e, f = D(1), E(2), F(3)
print(d, e, f, [d, e, f], len(d), len(e), d == D(1), e == E(2), hash(d), hash(e))
print(d + e, d - e, e + d, e - d, -d, d[4], list(d), 1 in d, d(5))
xs = [d, e, f, 1]
for x in xs[:3]:
    print(x, len(x), x == d, hash(x), x + d, x - d, -x, x[1], list(x), 2 in x, x(1), x.v)
c = copy.copy(d); c.v = 9
print(c, d, copy.deepcopy([f]))
print({d: 1}, type(d).__name__)
