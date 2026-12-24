class O:
    class I:
        def m(self): return type(self).__qualname__, type(self).__name__, self.m.__name__, self.m.__qualname__
    def f(self):
        def g(): pass
        class L: pass
        return g.__qualname__, L.__qualname__, L.__name__, type(L()).__qualname__
print(O.I().m(), O().f(), O.I.__qualname__, O.f.__qualname__)
x = [O(), O.I()]
for a in x: print(type(a).__qualname__, type(a).__name__, a.__class__.__qualname__)
class P:
    class I:
        pass
print(type(P.I()) is type(O.I()), type(P.I()) == type(P.I()), type(x[1]) is type(P.I()), type(x[1]) is type(x[0]), type(x[1]) is type(O.I()))
print(type(P.I()) is P.I, type(x[1]) is P.I, type(x[1]) is O.I, O.I is not type(x[1]), P.I, repr(O.I()).split(" at ")[0], type(3) is type(4), type(3) is type(True), type([]) is type([1]))
class E(Exception):
    class Inner(Exception): pass
    @classmethod
    def n(cls): return cls.__qualname__, cls.__name__
try: raise E.Inner("x")
except Exception as e: print(type(e).__qualname__, type(e).__name__, repr(e), E.n())
for c in (P.I, O.I, E.Inner): print(c.__name__, c.__qualname__, c)
