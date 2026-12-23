import functools
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum


def traced(f):
    @functools.wraps(f)
    def wrapper(self, *args, **kwargs):
        print(f"> {type(self).__name__}.{f.__name__}", args, kwargs)
        try:
            return f(self, *args, **kwargs)
        finally:
            print(f"< {f.__name__}")
    return wrapper


def non_negative(f):
    @functools.wraps(f)
    def wrapper(self, amount, note="none"):
        if amount < 0:
            raise ValueError(f"{f.__name__}: {amount} is negative")
        return f(self, amount, note)
    return wrapper


class Shape(ABC):
    def __init__(self, name):
        self.name = name

    @abstractmethod
    def area(self):
        ...

    @traced
    def describe(self, unit="cm"):
        return f"{self.name}: {self.area():.2f} {unit}"

    @traced
    def scale(self, k):
        return self.area() * k


class Square(Shape):
    def __init__(self, side):
        super().__init__("square")
        self.side = side

    @traced
    def area(self):
        return self.side ** 2.0


class Named(Square):
    def describe(self, unit="mm"):
        return "[" + super().describe(unit=unit) + "]"

    @traced
    def scale(self, k):
        return super().scale(k) + 1


@dataclass
class Wallet:
    owner: str
    cents: int = 0
    log: list = field(default_factory=list)

    @non_negative
    def put(self, amount, note="put"):
        self.cents += amount
        self.log.append((note, amount))
        return self.cents

    @traced
    def move(self, other, amount, *, fee=0):
        self.cents -= amount + fee
        return other.put(amount, note="moved")


class Level(Enum):
    LOW = 1
    HIGH = 2

    @traced
    def above(self, other):
        return self.value > other.value


shapes = [Square(2), Named(3)]
for s in shapes:
    print(s.describe())
    print(s.scale(2))
try:
    Shape("x")
except TypeError as e:
    print("abstract", "area" in str(e))
w, v = Wallet("ann", 100), Wallet("bob")
print(w.put(5), v.put(1, "gift"), v.put(amount=2))
print(w.move(v, 50, fee=1), w, v)
try:
    w.put(-1)
except ValueError as e:
    print(e)
print(Level.HIGH.above(Level.LOW))
