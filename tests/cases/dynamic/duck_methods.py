class Duck:
    def sound(self):
        return "quack"

    def move(self, dist):
        return f"waddles {dist}"


class Car:
    def sound(self):
        return "vroom"

    def move(self, dist):
        return f"drives {dist * 10}"


class Silent:
    def move(self, dist):
        return "stays"


things = [Duck(), Car(), Silent()]
for t in things:
    print(type(t).__name__, t.move(3), hasattr(t, "sound"))
    try:
        print(" ", t.sound())
    except AttributeError:
        print("  no sound")
    print(" ", getattr(t, "sound", lambda: "...")())
for name in ["move", "sound", "fly"]:
    print(name, [hasattr(t, name) for t in things])
moves = [t.move for t in things]
print([m(1) for m in moves])


def use(x):
    return x.sound() * 2


print(use(Duck()), use(Car()))
