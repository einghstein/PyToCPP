"""Small geometry helpers."""
import math

UNIT = "cm"


def circle_area(r: float) -> float:
    return math.pi * r * r


def rect_area(w: float, h: float) -> float:
    return w * h


class Point:
    def __init__(self, x: float, y: float) -> None:
        self.x = x
        self.y = y

    def distance(self, other: "Point") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


print("geometry loaded as", __name__)
