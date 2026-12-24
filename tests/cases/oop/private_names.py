from dataclasses import dataclass
class Account:
    __rate = 0.1
    __count = 0
    def __init__(self, owner, balance=0):
        self.owner = owner
        self.__balance = balance
        self.__log = []
        Account.__count += 1
    def __check(self, amount):
        if amount <= 0: raise ValueError("bad amount")
        self.__log.append(amount)
    def deposit(self, amount):
        self.__check(amount); self.__balance += amount
        return self
    @property
    def balance(self): return self.__balance
    @classmethod
    def opened(cls): return cls.__count
    @staticmethod
    def __helper(x): return x * 2
    def twice(self): return self.__helper(self.__balance), Account.__helper(3), self.__rate
    def history(self): return [a for a in self.__log if a > self.__rate]
class Savings(Account):
    __rate = 0.5
    def __init__(self, owner, balance=0):
        super().__init__(owner, balance)
        self.__balance = "own"
    def __check(self, amount): return "savings check"
    def show(self): return self.__balance, self.__check(1), self.__rate, self.balance
a, s = Account("a", 5), Savings("s", 7)
print(a.deposit(3).balance, s.deposit(1).balance, s.show(), a.twice(), s.twice(), s.history(), Account.opened())
print(hasattr(a, "__balance"), hasattr(a, "_Account__balance"), getattr(s, "_Savings__balance"), s._Account__balance)
try: print(a.__balance)
except AttributeError as e: print(e)
class _Node:
    __slots__ = ("__value", "next")
    def __init__(self, v): self.__value = v; self.next = None
    def get(self): return self.__value
    def f(self, __x=1, *, __y=2): return __x + __y
    class __Inner:
        def __init__(self): self.__z = 3
        def z(self): return self.__z
    def inner(self): return self.__Inner().z()
n = _Node(4); print(n.get(), n.f(), n.f(5), n.inner())
@dataclass
class P:
    __a: int = 1
    b: int = 2
print(P(), P(5, 6))
def outer():
    __v = 3
    class C:
        def go(self): return self.__w()
        def __w(self): return __name__
    return C().go(), __v
print(outer())
class Outer:
    class __In:
        def __run(self): return "ran"
        def names(self): return type(self).__name__, self.__run.__name__, self.__run()
        def __repr__(self): return type(self).__qualname__
    def make(self): return self.__In()
print(Outer().make(), Outer().make().names())
class A:
    def __init__(self): self.__x = 1
    def get(self): return self.__x
class B(A):
    def __init__(self):
        super().__init__(); self.__x = "b"
    def get2(self): return self.__x
b = B(); print(b.get(), b.get2())
