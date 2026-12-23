class Base:
    def __init__(self):
        print("Base init")
        self.trail = ["Base"]

    def hello(self):
        return "Base"


class Left(Base):
    def __init__(self):
        print("Left before")
        super().__init__()
        self.trail.append("Left")
        print("Left after")

    def hello(self):
        return "Left>" + super().hello()


class Right(Base):
    def __init__(self):
        print("Right before")
        super().__init__()
        self.trail.append("Right")
        print("Right after")

    def hello(self):
        return "Right>" + super().hello()

    def only_right(self):
        return "only right"


class Bottom(Left, Right):
    def __init__(self):
        super().__init__()
        self.trail.append("Bottom")

    def hello(self):
        return "Bottom>" + super().hello()


b = Bottom()
print(b.trail)
print(b.hello())
print(b.only_right())
print([c.__name__ for c in Bottom.__mro__])
print(isinstance(b, Right), issubclass(Left, Right))
print(Left().hello())
