"""The same for objects whose class is only known at run time."""


class Thing:
    def __init__(self, name):
        self.name = name * 12
        self.items = [name]

    def two(self, a, b, *rest, **named):
        return f"{self.name}({a}, {b}) {rest} {named}"

    def swap(self, owner, name):
        owner.thing = Thing(name)
        owner.call = owner.thing.two
        return self.name

    def __add__(self, other):
        holder.thing = 5
        return self.name + str(other)

    def __str__(self):
        holder.thing = None
        return "str of " + self.name


class Holder:
    def __init__(self):
        self.thing = Thing("a")
        self.call = self.thing.two
        self.table = {"t": self.thing}

    def swap(self, name):
        self.thing = Thing(name)
        self.call = self.thing.two
        return name

    def none(self, name):
        self.swap(name)
        return None

    def list_of(self, *names):
        self.swap(names[0])
        return list(names)


def pick(x):
    return x if x else 0


holder = Holder()
h = pick(holder)
print(h.thing.two(h.swap("b"), h.swap("c")), h.thing.name)
print(h.thing.two(*h.list_of("d", "e")), h.thing.name)
print(h.thing.two(1, 2, k=h.swap("f")), h.thing.name)
print(h.thing.two(h.none("g") or 1, h.none("h") or 2), h.thing.name)
print(h.call(h.swap("i"), h.swap("j")))
print(h.call(*h.list_of("k", "l")))
print(h.call(1, 2, k=h.swap("m")))
print(h.call(h.none("n") or 1, h.none("o") or 2))
print(h.thing.swap(h, "p"), h.thing.name)
print(h.thing.swap(h, h.swap("q")), h.thing.name)
print(h.thing + h.swap("r"), h.thing)
h.swap("s")
print(str(h.thing), h.thing)
h.swap("t")
print(f"{h.thing} and {h.thing}")
h.swap("u")
print(h.thing.items[h.none("v") or 0], h.thing.items)
h.thing.items[h.none("w") or 0] = "changed"
print(h.thing.items)
h.thing.items += [h.swap("x")]
print(h.thing.items)
print("{a} {}".format(h.swap("1"), a=h.thing.name), "{} {a}".format(h.thing.name, a=h.swap("2")))
