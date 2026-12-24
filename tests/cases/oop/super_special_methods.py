import functools
class Base:
    def __init__(self, v): self.v = v
    def __eq__(self, o): return self.v == o.v
    def __hash__(self): return hash(self.v)
    def __len__(self): return self.v
    def __bool__(self): return self.v > 2
    def __add__(self, o): return Base(self.v + o.v)
    def __lt__(self, o): return self.v < o.v
    def __getitem__(self, i): return self.v * i
    def __contains__(self, x): return x == self.v
    def __iter__(self): return iter(range(self.v))
    def __call__(self, x): return x * self.v
    def __format__(self, spec): return f"<{self.v}:{spec}>"
    def __enter__(self): print("enter"); return self
    def __exit__(self, a, b, c): print("exit"); return False
    def __int__(self): return self.v
    def __round__(self, n=0): return self.v + n
    def __neg__(self): return Base(-self.v)
    def __str__(self): return f"Base({self.v})"
    def __repr__(self): return f"Base!({self.v})"
class Sub(Base):
    def __eq__(self, o): return not super().__eq__(o)
    def __hash__(self): return super().__hash__() + 1
    def __len__(self): return super().__len__() + 1
    def __bool__(self): return not super().__bool__()
    def __add__(self, o): return super().__add__(o).v
    def __lt__(self, o): return super().__lt__(o) or True
    def __getitem__(self, i): return super().__getitem__(i) + 1
    def __contains__(self, x): return super().__contains__(x) or x == 0
    def __iter__(self): return iter([*super().__iter__(), 99])
    def __call__(self, x): return super().__call__(x) + 1
    def __format__(self, spec): return "S" + super().__format__(spec)
    def __enter__(self): super().__enter__(); print("sub enter"); return self
    def __exit__(self, a, b, c): print("sub exit"); return super().__exit__(a, b, c)
    def __int__(self): return super().__int__() * 10
    def __round__(self, n=0): return super().__round__(n) * 2
    def __str__(self): return "Sub:" + super().__str__()
    def __repr__(self): return "Sub:" + super().__repr__()
s = Sub(3); t = Sub(4)
print(s == t, s == Sub(3), hash(s) == hash(3) + 1, len(s), bool(s), s < t, s[2], 0 in s, 3 in s, 5 in s)
print(list(s), s(5), f"{s:x}", int(s), round(s), round(s, 2), s, repr(s), [s], (-s).v)
with s as q: print(q)
class Plain:
    def __init__(self): self.a = 1
    def __eq__(self, o): return super().__eq__(o)
    def __hash__(self): return 5
    def __str__(self): return "P" + str(super().__str__() == super().__repr__())
    def __repr__(self): return "plain"
p = Plain()
print(p == p, p == Plain(), str(p))
class MyErr(ValueError):
    def __init__(self, a, b):
        super().__init__(a)
        self.b = b
    def __str__(self): return super().__str__() + "/" + str(self.b)
    def __repr__(self): return super().__repr__() + "!"
print(MyErr("x", 2), repr(MyErr("y", 3)))
