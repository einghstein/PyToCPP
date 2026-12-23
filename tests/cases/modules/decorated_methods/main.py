import deco_tools
import deco_tools as tools
from deco_tools import Base, calls, clamp, record as rec


class Child(Base):
    def run(self, x, y=2):
        return super().run(x, y) * 2

    @rec
    def stop(self):
        return super().stop() + "!"

    @clamp(0, 10)
    def small(self, v):
        return v * 3

    @tools.percent
    def pct(self, v):
        return v + 50

    @deco_tools.record
    def values(self, *items, sep=","):
        return sep.join(str(i) for i in items)


class Dial:
    def __init__(self):
        self.raw = 0

    @property
    def level(self):
        return self.raw

    @level.setter
    @rec
    def level(self, v):
        self.raw = v

    @clamp(1, 5)
    def turn(self, by):
        self.raw += by
        return self.raw


class Plain:
    def hello(self):
        return "plain"


class Fancy(Plain):
    def hello(self):
        return "fancy"


c = Child()
print(c.run(1), c.run(1, 5), Base().run(3), c.stop())
print(c.small(2), c.small(9), c.small(-1), c.pct(60), c.pct(1) + 1)
print(c.values(1, 2, 3), c.values(4, 5, sep="-"), repr(c.values()))
d = Dial()
d.level = 3
print(d.level, d.turn(1), d.turn(10), d.turn(-90))
print(calls)
things = [Base(), c]
print([t.run(2) for t in things], [t.stop() for t in things])
hello = Plain.hello
print(hello(Fancy()), Plain.hello(Fancy()), Fancy().hello(), [f(Fancy()) for f in (Plain.hello, Fancy.hello)])
print(Base.run.__name__, Child.stop.__qualname__, Plain.hello.__qualname__)
