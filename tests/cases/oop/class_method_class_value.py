class A:
    reg = {}
    @classmethod
    def me(cls): return cls
    @classmethod
    def put(cls, name): A.reg[name] = cls; return cls.__name__
    @classmethod
    def pair(cls): return [cls, cls()]
    def hi(self): return type(self).__name__
class B(A): pass
print(A.me() is A, B.me() is B, A.put("a"), B.put("b"), sorted(A.reg), A.reg["b"]().hi(), B.pair()[1].hi(), B.pair()[0]().hi())
from enum import Enum
from abc import ABC, abstractmethod
class Color(Enum):
    RED = 1; BLUE = 2
    @classmethod
    def names(cls): return [c.name for c in cls] + [str(len(cls)), str(list(cls)[-1])]
    @classmethod
    def parse(cls, text): return next((c for c in cls if c.name == text.upper()), cls.RED)
print(Color.names(), Color.parse("blue"), Color.parse("?"))
class Shape(ABC):
    registry = {}
    def __init__(self, size=1): self.size = size
    @abstractmethod
    def area(self): ...
    @classmethod
    def register(cls, *names):
        def add(name): Shape.registry[name] = cls
        for n in names: add(n)
        return cls
    @classmethod
    def many(cls, count): return list(map(cls, range(count)))
    @classmethod
    def same(cls, other): return isinstance(other, cls), type(other) is cls, other.__class__ == cls, issubclass(cls, Shape), cls.__name__, repr(cls)
    @classmethod
    def later(cls): return lambda n: cls(n)
class Sq(Shape):
    def area(self): return self.size ** 2
class Cube(Sq):
    def area(self): return self.size ** 3
print(Sq.register("sq", "square") is Sq, Cube.register("cube").__name__)
print({k: (v.__name__, v(3).area()) for k, v in Shape.registry.items()})
print([s.area() for s in Cube.many(4)], [type(s).__name__ for s in Sq.many(2)], Sq.same(Cube(2)), Cube.same(Sq()), Cube.later()(2).area())
