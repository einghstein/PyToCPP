"""copy and deepcopy of classes based on dict that have __getattr__."""
import copy


class Settings(dict):
    def __getattr__(self, name):
        if name in self:
            return self[name]
        raise AttributeError(name)


class Strict(dict):
    def __getattr__(self, name):
        return self[name]


a = Settings(x=[1], y=2)
b = copy.copy(a)
c = copy.deepcopy(a)
b.x.append(2)
c.x.append(3)
print(a, b, c, type(c).__name__)
s = Strict(x=1)
print(copy.copy(s).x)
try:
    print(copy.deepcopy(s))
except KeyError as e:
    print("KeyError", e)
