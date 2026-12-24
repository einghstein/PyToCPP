from abc import ABC, abstractmethod
class A(ABC):
    def __init__(self, x=1): self.x = x
    @abstractmethod
    def f(self): ...
class B(A):
    def f(self): return self.x
ks = {"a": A, "b": B}
for k, c in ks.items():
    try: print(k, c.__name__, c(4).f())
    except TypeError as e: print(e)
class C(ABC):
    def __init__(self, a, *, b): self.a, self.b = a, b
    @abstractmethod
    def g(self): ...
    @abstractmethod
    def h(self): ...
class D(C):
    def g(self): return self.a
    def h(self): return self.b
made = []
for c in (C, D, A):
    try: x = c(1, b=2) if c is not A else c(); made.append((c.__name__, x.g(), x.h()))
    except TypeError as e: print(c, e)
print(made, issubclass(D, C), [k.__name__ for k in (A, B, C, D) if k is not C])
def build(kind: type[A]): return kind(7)
print(build(B).f())
try: build(A)
except TypeError as e: print(e)
