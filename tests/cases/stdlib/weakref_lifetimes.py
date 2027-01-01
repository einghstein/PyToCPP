import weakref
class N:
    def __init__(self, name): self.name = name
def t1():
    a = N("a"); r = weakref.ref(a); a = None; print("t1", r() is None)
def t2():
    a = N("a"); r = weakref.ref(a); print(r().name); a = None; print("t2", r() is None)
def t3():
    a = N("a"); r = weakref.ref(a); print(r() is a); a = None; print("t3", r() is None)
def t4():
    a = N("a"); r = weakref.ref(a); print(r == weakref.ref(a), weakref.getweakrefcount(a)); a = None; print("t4", r() is None)
t1(); t2(); t3(); t4()
g = N("g"); w = weakref.ref(g); g = None; print("g", w() is None)
h = N("h"); w = weakref.ref(h); del h; print("h", w() is None)
