import math
from abc import ABC, abstractmethod


class Shape(ABC):
    def __init__(self, name: str) -> None:
        self.name = name

    @abstractmethod
    def area(self) -> float:
        ...

    @abstractmethod
    def perimeter(self) -> float:
        ...

    def summary(self) -> str:
        return f"{self.name:<8} area={self.area():8.3f} perim={self.perimeter():8.3f}"


class Circle(Shape):
    def __init__(self, r: float) -> None:
        super().__init__("circle")
        self.r = r

    def area(self) -> float:
        return math.pi * self.r ** 2

    def perimeter(self) -> float:
        return 2 * math.pi * self.r


class Rect(Shape):
    def __init__(self, w: float, h: float, name: str = "rect") -> None:
        super().__init__(name)
        self.w, self.h = w, h

    def area(self) -> float:
        return self.w * self.h

    def perimeter(self) -> float:
        return 2 * (self.w + self.h)


class Square(Rect):
    def __init__(self, s: float) -> None:
        super().__init__(s, s, "square")


class Broken(Shape):
    def area(self) -> float:
        return 0.0


shapes: list[Shape] = [Circle(1.5), Rect(2.0, 3.5), Square(2.0)]
for s in sorted(shapes, key=lambda s: s.area()):
    print(s.summary())
print(sum(s.area() for s in shapes))
print(max(shapes, key=lambda s: s.perimeter()).name)
for cls in ("shape", "broken"):
    try:
        if cls == "shape":
            Shape("x")
        else:
            Broken("y")
    except TypeError:
        print("cannot instantiate", cls)
