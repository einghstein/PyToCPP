# expect-error: has a function for each of A and B, and class C is both
from functools import singledispatchmethod

class A: pass
class B: pass
class C(A, B): pass
class Visitor:
    @singledispatchmethod
    def visit(self, x): return 1
    @visit.register
    def _(self, x: A): return 2
    @visit.register
    def _(self, x: B): return 3
print(Visitor().visit(C()))
