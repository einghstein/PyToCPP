class Plugin:
    found = []
    limit = 2
    @classmethod
    def create(cls, *args, **kw):
        obj = cls(*args, **kw); cls.found.append(cls); return obj
    @classmethod
    def defaults(cls): return {"name": cls.__name__, "limit": cls.limit, "kind": cls}
    @classmethod
    def chain(cls, n): return [cls] + (cls.chain(n - 1) if n else [])
class Fast(Plugin):
    limit = 9
    def __init__(self, speed=3): self.speed = speed
print(type(Plugin.create()).__name__, Fast.create(speed=5).speed, Fast.create(1).speed, [c.__name__ for c in Plugin.found])
d = Fast.defaults(); print(d["name"], d["limit"], d["kind"] is Fast, d["kind"]().speed, len(Fast.chain(2)), Fast.chain(1)[1] is Fast, Fast().defaults()["name"])
