class E(Exception):
    def __init__(self, m):
        Exception.__init__(self, m)
        self.m = m
    def __str__(self):
        return "E:" + Exception.__str__(self) + BaseException.__repr__(self)
try:
    raise E("boo")
except E as e:
    print(e, e.args, e.m)
class F(E):
    def __init__(self, n):
        E.__init__(self, n * 2)
try:
    raise F("x")
except E as e:
    print(e, e.args, e.m)

import threading
class W(threading.Thread):
    def __init__(self, n):
        threading.Thread.__init__(self, name=f"w{n}")
        self.n = n
    def run(self):
        print(self.name, self.n)
w = W(4); w.start(); w.join()

from dataclasses import dataclass
class A:
    def __init__(self):
        object.__init__(self)
        self.k = 3
    def __eq__(self, o):
        return self.k == o.k
    def __hash__(self):
        return 7
    def __repr__(self):
        return "A" + object.__repr__(self)[:10]
    def __str__(self): return "str"
a = A()
print(a == a, a == A(), repr(a), a)
class Oops(ValueError):
    def __str__(self): return "mine"
def show(e):
    return ValueError.__str__(e) + "|" + str(e) + "|" + Exception.__repr__(e)
print(show(Oops("orig")))
@dataclass(frozen=True)
class P:
    x: int
    y: int = 0
    def __post_init__(self):
        object.__setattr__(self, "y", self.x * 2)
print(P(4))
@dataclass(frozen=True, order=True)
class Money:
    cents: int
    text: str = ""
    def __post_init__(self):
        if self.cents < 0:
            raise ValueError("negative")
        object.__setattr__(self, "text", f"{self.cents / 100:.2f}")
    def __add__(self, other):
        return Money(self.cents + other.cents)
m = Money(250) + Money(199)
print(m, m > Money(3), hash(m) == hash(Money(449)))
try:
    m.cents = 4
except AttributeError as e:
    print(type(e).__name__, e)
class Plain: pass
print(object.__eq__(a, a), Plain() == Plain())
