"""An attribute of an object may hide a method of its base class, as `self.groups` does in many pygame programs."""


class Base:
    def __init__(self, *args):
        self.args = args

    def names(self):
        return ["base"]

    def show(self):
        return "Base.show " + str(len(self.names()))


class Hides(Base):
    def __init__(self):
        self.names = ("a", "b", "c")
        Base.__init__(self, self.names)

    def count(self):
        return len(self.names)


class Callable(Base):
    def __init__(self, n):
        super().__init__(n)
        self.names = lambda: ["x"] * n


class Below(Hides):
    pass


plain = Base(1)
print(plain.names(), plain.show())
h = Hides()
print(h.names, h.args, h.count())
b = Below()
print(b.names, b.count())
c = Callable(4)
print(c.names(), c.show())
for one in (plain, h, b, c):
    try:
        print(one.show())
    except TypeError as e:
        print("TypeError", e)
print(Base.names(h))


class Late(Base):
    def __init__(self):
        super().__init__()
        print(self.show())
        self.names = lambda: [1, 2]


late = Late()
print(late.show())
late.names = lambda: []
print(late.show())

