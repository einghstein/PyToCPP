class Vec:
    def __init__(self, x): self.x = x
    def __add__(self, o): return Vec(self.x + o.x)
class Scaled(Vec):
    def __mul__(self, k): return Vec(self.x * k)
class Neg(Vec):
    def __neg__(self): return Vec(-self.x)
    def __sub__(self, o): return Vec(self.x - o.x)
class All(Scaled, Neg):
    def __floordiv__(self, k): return Vec(self.x // k)
items = [All(7), "text", 5]
a = items[0]
print((a + a).x, (a * 3).x, (-a).x, (a - All(2)).x, (a // 2).x)
try:
    print(a / 2)
except TypeError as e:
    print(e)
