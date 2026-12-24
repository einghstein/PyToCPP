class Base:
    a = "base a"
    def hello(self): return "hello " + self.a
class Named(Base):
    n = "named"
    def __init__(self):
        self.x = 1
    def only_named(self): return "on"
class Sized(Base):
    z = 5
    a = "sized a"
    def __init__(self):
        self.y = 2
    @property
    def area(self): return self.z * 2
    def only_sized(self, k): return k + self.y
class Both(Named, Sized):
    def __init__(self):
        Named.__init__(self)
        Sized.__init__(self)
b = Both()
things = [b, 3, "s"]
t = things[0]
print(t.x, t.y, t.z, t.n, t.a, t.area)
print(t.only_named(), t.only_sized(4), t.hello())
for name in ["x", "y", "z", "n", "a", "area", "nope"]:
    print(name, hasattr(b, name), getattr(b, name, "-"))
setattr(b, "y", 20)
setattr(b, "x", 10)
print(b.x, b.y, t.only_sized(1))
