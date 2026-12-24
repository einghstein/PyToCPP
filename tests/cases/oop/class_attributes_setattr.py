import copy
class Config:
    debug = False
    level: int = 1
    name: str = "default"
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
    def get(self, k):
        return getattr(self, k)

c = Config(level=5)
d = Config()
Config.level = 9
Config.debug = True
print(c.level, d.level, c.debug, c.get("level"), d.get("level"), d.get("name"))
setattr(d, "level", 3)
e = copy.copy(d); f = copy.deepcopy(c); g = copy.copy(Config())
Config.level = 11
Config.name = "x"
print(d.level, e.level, f.level, g.level, g.name)
print(getattr(c, "debug"), hasattr(c, "nope"))
def anything(x):
    return x.level
print([anything(z) for z in (c, d, e, f, g)])

class Counter:
    total = 0
    limit = 3
    def __init__(self):
        type(self).total += 1
        self.__class__.limit += 1
        self.id = self.total
class Sub(Counter):
    pass
Counter(); Sub(); x = Sub()
print(Counter.total, Sub.total, x.id, Counter.limit, Sub.limit)
