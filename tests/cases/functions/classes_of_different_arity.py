class A:
    def __init__(self, a, b): self.a, self.b = a, b
class B:
    def __init__(self, a): self.a = a
class C:
    def __init__(self, a, b, c=3): self.a = a
def f(x): return x
def g(x, y): return x + y
reg = {}
for cls in (A, B, C): reg[cls.__name__] = cls
print(sorted(reg), [k.__name__ for k in reg.values()])
for fn in (f, g): print(fn.__name__)
print(reg["A"](1, 2).b, reg["B"](5).a)
try: reg["B"](1, 2)
except TypeError as e: print(e)
try: reg["A"](1)
except TypeError as e: print(e)
