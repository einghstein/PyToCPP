class Shape:
    color = "a"
    def set(self, c):
        self.color = c
class Ring(Shape):
    color = "b"
r = Ring()
print(r.color)
r.set("x")
print(r.color, Ring.color, Shape.color)

class Shape2:
    color = "a"
class Ring2(Shape2):
    color = "b"
    def set(self, c):
        self.color = c
r = Ring2()
print(r.color)
r.set("x")
print(r.color, Ring2.color, Shape2.color)
r.color = "y"
print(r.color, Ring2.color, Shape2.color)

class A:
    v = 1
    def bump(self): self.v += 1
class B(A):
    v = 2
class C(A):
    v = 3
class D(B, C):
    pass
class E2(C, B):
    v = 9
d = D(); d.bump(); e = E2(); e.bump()
print(d.v, e.v, D.v)
