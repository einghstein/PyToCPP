"""hasattr() on values of unknown type, where a class, its base or its subclass has __getattr__."""


class Plain:
    def __init__(self):
        self.x = 1


class Hooked:
    def __init__(self):
        self.x = 2

    def __getattr__(self, name):
        if name.startswith("magic"):
            return name.upper()
        raise AttributeError(name)


class Child(Hooked):
    def __init__(self):
        super().__init__()
        self.y = 3


class Late(Plain):
    def __init__(self):
        super().__init__()
        self.z = 4

    def __getattr__(self, name):
        if name == "magic_late":
            return 5
        raise AttributeError(name)


things = [Plain(), Hooked(), Child(), Late(), 7]
for thing in things:
    print([hasattr(thing, n) for n in ("x", "y", "z", "magic", "magic_late", "other", "__class__")],
          getattr(thing, "x", None), getattr(thing, "magic", "none"), getattr(thing, "magic_late", "none"))
