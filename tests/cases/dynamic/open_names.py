import json


class Box:
    def __init__(self):
        self.items = {"a": 1}
        self.get = None
        self.count = 3

    def total(self):
        return sum(self.items.values()) + self.count


class Runner:
    def __init__(self, action):
        self.action = action


class Fire:
    def __init__(self, damage=9, area=1):
        self.damage = damage * area


class Tele:
    def __init__(self):
        self.damage = 0


data = json.loads('{"m": {"x": 1, "y": 2}, "l": [3, 3]}')
print(sorted(data["m"].items()), data["m"].get("z", 5), data["l"].count(3))
b = Box()
print(b.total(), b.items)
things = [b, Runner(lambda x: x + 1), data]
print(things[1].action(4), things[2].items() == data.items())
for i in (0, 1):
    try:
        print(things[i].items())
    except (TypeError, AttributeError) as e:
        print(type(e).__name__, e)
things[1].action = len
print(things[1].action("abc"))
makers = {"f": Fire, "t": Tele}
print([makers[k]().damage for k in "ft"], Fire(2, 3).damage)
one = Fire
many = [one, Tele, Fire]
print([m().damage for m in many], many[2](4).damage, many[0] is one, many[0] is Fire, many[1] is one)
point = Fire()
for name in ("damage", "extra"):
    print(name, hasattr(point, name), getattr(point, name, "no"))
for name, value in (("damage", 5), ("damage", 7)):
    setattr(point, name, value)
print(point.damage + 1)
print([getattr(b, n) for n in ["count", "items"]])


class Mob:
    def __init__(self, pos, depth=1, *, name="mob"):
        self.text = f"{pos} {depth} {name}"


spawns = [(Mob, 3)]
for cls, n in spawns:
    print(cls(n, 2).text, "|", cls(n).text, "|", cls(n, name="x").text, "|", cls(depth=4, pos=0).text)
