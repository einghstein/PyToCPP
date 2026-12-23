class Base:
    def __init__(self):
        self.log = ["base"]
        self.size = 7

class Left(Base):
    def __init__(self):
        super().__init__()
        self.log.append("left")

class Right(Base):
    def __init__(self):
        super().__init__()
        self.log.append("right")
        self.extra = 3.5

class Bottom(Left, Right):
    pass

class Plain:
    pass

    pass

b = Bottom()
print(b.log, b.size, b.extra)

def total(*nums, start=0):
    return sum(nums) + start

fns = {"t": total, "m": max}
print(total(1, 2, 3), fns["t"](4, 5), total(*[1, 2], start=10), total())
mixed = [1, 2.5, True]
print(sum(mixed), sum((1, 2.5)), sum(tuple(mixed)), sum({1: "a", 2.5: "b"}), sum([[1], [2, 3]], []), sum(x for x in mixed))
