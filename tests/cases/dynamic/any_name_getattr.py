"""getattr with names from variables; open() with values of unknown type."""
import sys


class Thing:
    def __init__(self):
        self.size = 3
        self.name = "box"


class Holder:
    def __init__(self, dest):
        self.dest = dest


def read(thing, holder):
    return getattr(thing, holder.dest, None), hasattr(thing, holder.dest)


print(read(Thing(), Holder("size")), read(Thing(), Holder("nothing")))
odd = [Holder("name"), 5]
print(getattr(Thing(), odd[0].dest, "?"), getattr(Thing(), odd[0].dest))
try:
    print(getattr(Thing(), odd[1], "?"))
except TypeError:
    print("TypeError")


def words_of(args=None):
    words = sys.argv[1:] if args is None else list(args)
    words.append("end")
    return words


mixed = [1, "a"]
print(words_of(), words_of(mixed), words_of(("x", None)))


def first(flag, items):
    chosen = [1, 2, 3] if flag else list(items)
    chosen.append("s")
    return chosen


print(first(True, "ab"), first(False, "ab"))


class Opener:
    def __init__(self, mode="r", encoding=None, errors=None, buffering=-1):
        self.mode = mode
        self.encoding = encoding
        self.errors = errors
        self.buffering = buffering

    def open(self, name):
        return open(name, self.mode, self.buffering, self.encoding, self.errors)


with Opener("w", "utf-8", "strict").open("any_open.txt") as f:
    f.write("héllo\n")
with Opener().open("any_open.txt") as f:
    print(f.read().strip())
options = {"encoding": "latin-1", "errors": None, "n": 1}
with open("any_open.txt", encoding=options["encoding"], errors=options["errors"]) as f:
    print(ascii(f.read()))
