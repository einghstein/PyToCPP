import json
from dataclasses import dataclass


@dataclass
class Options:
    seed: int = 0
    demo: bool = False
    delay: float = 0.5
    name: str = ""
    extra: list = None


def parse(words):
    o = Options()
    it = iter(words)
    for word in it:
        name = word.lstrip("-")
        if name in ("demo",):
            setattr(o, name, True)
        elif name in ("seed", "turns"):
            try:
                setattr(o, name, int(next(it)))
            except AttributeError as e:
                print(e)
        elif name == "delay" and o.delay:
            setattr(o, name, float(next(it)))
        elif name == "name":
            setattr(o, name, next(it))
    return o


o = parse("--demo --seed 5 --delay 2 --name bob".split())
print(o, o.seed + 1, o.delay * 2, o.name.upper())


class Unit:
    def __init__(self):
        self.hp = 5
        self.pos = (1, 2)
        self.tags = ["a"]
        self._level = 1

    @property
    def level(self):
        return self._level

    @level.setter
    def level(self, v):
        self._level = v * 10


class Boss(Unit):
    kind = "boss"


u = Unit()
b = Boss()
for name, value in (("hp", 7), ("level", 3)):
    setattr(u, name, value)
    setattr(b, name, value)
print(u.hp + 1, u.level, b.hp, b.level)
setattr(b, "pos", (3, 4))
setattr(b, "tags", ["x", "y"])
b.tags.append("z")
print(b.pos[0] + 1, b.tags, u.pos, u.tags)


def change(unit, key, value):
    if key in ("hp", "pos"):
        key = "hp"
        setattr(unit, key, value)
    else:
        setattr(unit, key, value)


change(u, "pos", 99)
change(u, "tags", 1.5)
print(u.hp, u.pos, u.tags)
data = json.loads('{"hp": 3, "pos": [5, 6]}')
for key in data:
    setattr(u, key, data[key])
print(u.hp, u.pos, [getattr(u, k) for k in sorted(data)])


def later(units):
    jobs = []
    for unit in units:
        for key in ("hp", "tags"):
            if key == "hp":
                jobs.append(lambda: setattr(unit, key, "late"))
    for job in jobs:
        job()


later([b])
print(b.hp, b.tags)
setattr(u, "hp", None)
print(u.hp, u.hp is None)
