"""Classes held in variables: their class attributes are found by name."""
from typing import Any, ClassVar


class Shape:
    kind: ClassVar[str] = "shape"
    sides = 0
    tags: ClassVar[list[str]] = []
    registry: ClassVar[dict[str, "type[Shape]"]] = {}

    def __init__(self, size: int) -> None:
        self.size = size

    def area(self) -> float:
        return 0.0


def register(cls: type[Shape]) -> type[Shape]:
    Shape.registry[cls.kind] = cls
    return cls


@register
class Square(Shape):
    kind = "square"
    sides = 4
    tags = ["flat"]

    def area(self) -> float:
        return float(self.size ** 2)


@register
class Triangle(Shape):
    kind = "triangle"
    sides = 3

    def area(self) -> float:
        return self.size * self.size / 2


class Tile(Square):
    colour = "blue"


class Named:
    label = "named"


class Both(Named, Tile):
    sides = 5


def describe(cls: type[Shape]) -> str:
    return f"{cls.__name__}:{cls.kind}:{cls.sides}:{cls.tags}:{cls(2).area()}"


def loose(cls: Any) -> str:
    return f"{cls.__name__} {cls.sides} {getattr(cls, 'colour', 'none')} {hasattr(cls, 'label')}"


for name, cls in sorted(Shape.registry.items()):
    print(name, describe(cls), cls.sides + 1)
for each in (Shape, Tile, Both):
    print(describe(each), "|", loose(each))
Shape.registry["square"].tags.append("four")
print(Square.tags, Tile.tags, Shape.tags)
Tile.kind = "tile"
print(describe(Tile), describe(Square))
Square.sides = 40
print(describe(Tile), describe(Both), describe(Square))
kinds = [Square, Triangle]
print([k.kind for k in kinds], max(kinds, key=lambda k: k.sides).kind)
print({k: k.sides for k in kinds}[Triangle])


def make(size: int) -> Shape:
    return Square(size)


for maker in (Triangle, make):
    try:
        print(maker(3).area(), maker.kind)
    except AttributeError as e:
        print("AttributeError:", e)
for each in [Named, Shape]:
    try:
        print(loose(each))
    except AttributeError as e:
        print("AttributeError:", e)
