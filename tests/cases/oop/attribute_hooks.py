"""__getattr__, __setattr__ and __delattr__."""
import json


class AttrDict(dict):
    def __getattr__(self, name):
        try:
            value = self[name]
        except KeyError:
            raise AttributeError(f"no setting {name!r}") from None
        return AttrDict(value) if isinstance(value, dict) else value

    def __setattr__(self, name, value):
        self[name] = value

    def __delattr__(self, name):
        try:
            del self[name]
        except KeyError:
            raise AttributeError(name)


class Namespace(dict):
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__
    __delattr__ = dict.__delitem__


class Recorder:
    """A proxy that writes down which methods are called."""
    def __init__(self, target):
        self._target = target
        self.calls = []

    def __getattr__(self, name):
        attribute = getattr(self._target, name)
        if not callable(attribute):
            return attribute

        def wrapper(*args):
            self.calls.append((name, args))
            return attribute(*args)
        return wrapper


class Engine:
    def __init__(self):
        self.speed = 0

    def faster(self, by):
        self.speed += by
        return self.speed

    def stop(self):
        self.speed = 0


class Row:
    """Columns as attributes."""
    def __init__(self, names, values):
        self.names = names
        self.values = values

    def __getattr__(self, name):
        if name in self.names:
            return self.values[self.names.index(name)]
        raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")


class Api:
    def __init__(self, path=""):
        self.path = path

    def __getattr__(self, name):
        return Api(f"{self.path}/{name}")

    def __call__(self, **options):
        return self.path + "?" + "&".join(f"{k}={v}" for k, v in options.items())


cfg = AttrDict(host="localhost", port=80)
cfg.debug = True
cfg.port += 1
cfg.tags = ["a"]
cfg.tags += ["b"]
cfg.db = {"name": "main", "user": {"id": 7}}
print(cfg.host, cfg["port"], cfg.debug, cfg.tags, cfg.db.name, cfg.db.user.id)
print(json.dumps(cfg), len(cfg), sorted(cfg))
del cfg.debug
for name in ("debug", "host"):
    print(name, hasattr(cfg, name), getattr(cfg, name, "unset"))
try:
    cfg.nothing
except AttributeError as e:
    print("AttributeError:", e)
try:
    del cfg.nothing
except AttributeError as e:
    print("AttributeError:", e)
ns = Namespace(a=1)
ns.b = 2
del ns.a
print(ns, ns.a, ns.b, ns.items())
engine = Engine()
spy = Recorder(engine)
print(spy.faster(5), spy.faster(3), spy.speed, spy.calls)
spy.stop()
print(engine.speed, spy.calls[-1], hasattr(spy, "speed"), hasattr(spy, "wings"))
try:
    spy.fly()
except AttributeError as e:
    print("AttributeError:", e)
rows = [Row(["id", "name"], [1, "Ada"]), Row(["id", "name"], [2, "Alan"])]
print([r.name for r in rows], sum(r.id for r in rows), getattr(rows[0], "na" + "me"))
try:
    print(rows[0].age)
except AttributeError as e:
    print("AttributeError:", e)
api = Api("http://x")
print(api.users.list(page=2, size=10), api.a.b.c.path)
mixed = [cfg, rows[0], engine]
for m in mixed:
    print(type(m).__name__, getattr(m, "host", None), getattr(m, "speed", "no speed"), hasattr(m, "name"))
