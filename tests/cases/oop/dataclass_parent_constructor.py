from dataclasses import dataclass, field
@dataclass
class A:
    x: int
    y: int = 2
class B(A):
    def __init__(self, z):
        A.__init__(self, z)
        self.z = z
b = B(5); print(b.x, b.y, b.z, b)
