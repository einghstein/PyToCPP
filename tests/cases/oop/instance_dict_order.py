from dataclasses import dataclass, field
from typing import Generic, TypeVar
class A0:
    def __init__(self, x):
        if x:
            self.a = 1; self.c = 2
        else:
            self.a = 5; self.c = 6
        self.b = 2
print(vars(A0(1)), vars(A0(0)))
class A1:
    def __init__(self, x):
        if x < 0:
            raise ValueError('neg')
        self.a = x
        if x > 5: self.big = True
        elif x > 3: self.big = None
        else: self.big = False
print(vars(A1(1)), vars(A1(9)))
try: A1(-1)
except ValueError as e: print(e)
class M2:
    def __init__(self): self.m = 1; super().__init__()
class N2:
    def __init__(self): self.n = 1
class C2(M2, N2):
    def __init__(self): self.c = 0; super().__init__(); self.d = 1
class D2(M2, N2):
    def __init__(self): N2.__init__(self); M2.__init__(self); self.e = 1
print(vars(C2()), vars(D2()), vars(M2()), vars(N2()))
class A3:
    def __init__(self, v): self.v = v; self.w = 1
    @property
    def v(self): return self._v
    @v.setter
    def v(self, x): self._v = x * 2
print(vars(A3(2)))
T4 = TypeVar('T4')
class B4(Generic[T4]):
    def __init__(self, x: T4): self.x = x
print(vars(B4(1)))
class A5:
    def __init__(self): self.a = 1; self.b = 'q'
    def pairs(self): return ', '.join(f'{k}={v}' for k, v in self.__dict__.items() if not k.startswith('_'))
    def key(self): return tuple(self.__dict__.values())
    def __hash__(self): return hash(tuple(sorted(self.__dict__.items())))
    def __eq__(self, o): return isinstance(o, A5) and vars(self) == vars(o)
print(A5().pairs(), A5().key(), len({A5(), A5()}))
class A6:
    def __init__(self, a=0, b=0): self.a = a; self.b = b
def f6(a, b): return a + b
x = A6(1, 2); print(f6(**vars(x))); y = A6(**vars(x)); print(vars(y))
class B7:
    def __init__(self): self.q = 1
for o in [B7(), 3]:
    try: print(o.__dict__)
    except AttributeError as e: print(e)
xs8 = []
class A8:
    def __init__(self):
        xs8.append(self)
        self.b = 2
    def mark(self): self.b = 1
A8(); print(vars(xs8[0]))
@dataclass
class A9:
    x: int = 1
    y: int = 2
@dataclass
class B9(A9):
    z: int = 3
    x: int = 9
print(vars(B9()), vars(A9(5)))
@dataclass(kw_only=True, frozen=True)
class A10:
    x: int
    y: int = 2
print(vars(A10(x=1)), A10(x=1).__dict__ == A10(x=1, y=2).__dict__)
