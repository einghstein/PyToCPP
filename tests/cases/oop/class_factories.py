import random


class Item:
    def __init__(self, name):
        self.name = name


class Fire(Item):
    def __init__(self, damage=9, *, area=2):
        super().__init__("fire")
        self.damage = damage * area


class Tele(Item):
    def __init__(self):
        super().__init__("tele")


class Potion(Item):
    def __init__(self, power, name="potion"):
        super().__init__(name)
        self.power = power


def make(kind, *args):
    makers = {"Fire": Fire, "Tele": Tele, "Potion": Potion}
    return makers[kind](*args)


def plain(kind):
    return {"Fire": Fire, "Tele": Tele}[kind]()


print(make("Fire").damage, make("Fire", 3).damage, make("Tele").name, make("Potion", 5).power, make("Potion", 5, "big").name)
print(plain("Fire").damage, plain("Tele").name)
try:
    make("Potion")
except TypeError as e:
    print(e)
for cls in random.Random(1).choices([Fire, Tele], [3, 1], k=5):
    print(cls.__name__, cls().name)
