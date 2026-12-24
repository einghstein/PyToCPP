class A:
    v = 1
    def get(self): return self.v
class B(A):
    v = 2
class C(A):
    v = 3
class D(B, C):
    pass
class E2(C, B):
    pass
class F(C, B):
    v = 7
class G(F):
    pass
print([x().get() for x in (A, B, C, D, E2, F, G)], D.v, E2.v, G.v)
A.v = 5; C.v = 6; G.v = 8; D.v = 11
print([x().get() for x in (A, B, C, D, E2, F, G)], D.v, E2.v, G.v)
