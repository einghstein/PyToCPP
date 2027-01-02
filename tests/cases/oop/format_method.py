"""__format__ without annotations, used only through f-strings and format()."""


class Plain:
    def __format__(self, spec):
        return f"<{spec}>"


class Money:
    def __init__(self, cents):
        self.cents = cents

    def __format__(self, spec):
        if spec.endswith("e"):
            return format(self.cents / 100, spec[:-1] or ".2f") + " EUR"
        return f"{self.cents:{spec}}"


class Child(Money):
    def __format__(self, how):
        return "child " + super().__format__(how)


width = 7
print(f"{Plain()}{Plain():a}{Plain():>5}", format(Plain(), "xy"), format(Plain()), "{:q}".format(Plain()))
print(f"{Money(1234):e}|{Money(1234):8.1fe}|{Money(55):>{width}}|{Child(99):05}|{Child(250):e}")
mixed = [Plain(), 3, "text", 2.5, Child(7)]
print([f"{x:>6}" for x in mixed])
