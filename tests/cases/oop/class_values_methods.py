"""Class methods and static methods called on a class that is held in a variable."""
from typing import Any


class Shape:
    title = "shape"
    made = 0

    def __init__(self, size: int = 1) -> None:
        self.size = size

    @classmethod
    def parse(cls, text: str, *, double: bool = False) -> "Shape":
        cls.made += 1
        return cls(int(text) * (2 if double else 1))

    @staticmethod
    def unit() -> str:
        return "cm"

    def describe(self) -> str:
        return f"{type(self).__name__}({self.size})"


class Square(Shape):
    title = "square"

    @staticmethod
    def unit() -> str:
        return "mm"


class Cube(Square):
    @classmethod
    def parse(cls, text: str, *, double: bool = False) -> "Shape":
        found = super().parse(text, double=double)
        found.size += 100
        return found


kinds = {"shape": Shape, "square": Square, "cube": Cube}
for name, kind in kinds.items():
    x = kind.parse("4")
    print(name, x.describe(), kind.parse(text="5", double=True).describe(), kind.unit(), kind.title, kind.made)
print([k.unit() for k in (Shape, Square)], Shape.made, Square.made, Cube.made)


def loose(k: Any) -> str:
    return k.parse("7").describe() + k.unit()


print(loose(Square), loose(Cube))


class Other:
    pass


for k in (Shape, Other):
    try:
        print(loose(k))
    except AttributeError as e:
        print("AttributeError:", e)
make = Square.parse
print(make("3").describe(), getattr(Cube, "unit")())
