"""isinstance() with a class that the program never passes there."""
from typing import Any
class A:
    def one(self) -> int: return 1
class B:
    def __init__(self) -> None: self.kids = [A()]
    def root(self) -> A: return self.kids[0]
def f(x: Any) -> int:
    a: A = x.root() if isinstance(x, B) else x
    return a.one()
def g(x: Any) -> int:
    if isinstance(x, B):
        for k in x.kids:
            print(k.one())
        return x.root().one() + 1
    return x.one()
def h(x: Any) -> int:
    if not isinstance(x, B):
        return x.one()
    return len(x.kids)
def i(x: Any) -> bool:
    return isinstance(x, B) and x.root().one() == 1
print(f(A()), g(A()), h(A()), i(A()))
