"""The purpose of
    this file: a docstring, a, b = x, y in a class body, setattr with a variable name."""


class Shape:
    symbol, colour = "?", "white"
    [width, height] = [2, 3]

    def show(self):
        return f"{self.symbol} {self.colour} {self.width * self.height}"


class Star(Shape):
    symbol, colour, slot = "*", "blue", None


class Options:
    def __init__(self):
        self.depth = 1
        self.name = "x"
        self.fast = False


class Other:
    def __init__(self):
        self.depth = 5
        self.name = "other"


print(__doc__)
print(Shape().show(), "|", Star().show(), Star.slot, Star.width)
options, other = Options(), Other()
for name, value in {"depth": 3, "name": "deep", "fast": True}.items():
    setattr(options, name, value)
print(options.depth + 1, options.name, options.fast, other.depth * 2, other.name.upper())
print([getattr(other, n) for n in ("depth", "name")], getattr(options, "nothing", "none"), hasattr(other, "fast"))
