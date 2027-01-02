"""More ways of using classes based on list and dict."""
import copy
import heapq
import json
import random
from collections import defaultdict, OrderedDict
from typing import Dict, Generic, List, TypeVar
import collections
import pprint

T = TypeVar("T")


class TypedList(List[int]):
    """Checks what goes in."""
    def append(self, item):
        if not isinstance(item, int):
            raise TypeError(f"only ints, not {type(item).__name__}")
        super().append(item)

    def extend(self, items):
        for x in items:
            self.append(x)


class History(list):
    def __init__(self, limit, items=()):
        list.__init__(self, items)
        self.limit = limit

    def append(self, item):
        list.append(self, item)
        while len(self) > self.limit:
            del self[0]

    def __repr__(self):
        return f"History({super().__repr__()}, limit={self.limit})"


class NoInit(list):
    def __init__(self, name):
        self.name = name

    def add(self, x):
        self.append(x)
        return self


class Inventory(Dict[str, int]):
    def add(self, name, count=1):
        self[name] = self.get(name, 0) + count

    def remove(self, name, count=1):
        have = self[name]
        if have < count:
            raise ValueError(f"only {have} of {name}")
        if have == count:
            del self[name]
        else:
            self[name] -= count

    @property
    def total(self):
        return sum(self.values())

    def __add__(self, other):
        out = Inventory(self)
        for k, v in other.items():
            out.add(k, v)
        return out


class Registry(dict):
    def register(self, name):
        def deco(fn):
            self[name] = fn
            return fn
        return deco


class KeyDefault(collections.defaultdict):
    def __missing__(self, key):
        value = self[key] = len(key)
        return value


class Ordered(OrderedDict):
    def first(self):
        return next(iter(self))


class Logged(dict):
    log = []

    def __setitem__(self, k, v):
        self.log.append(k)
        super().__setitem__(k, v)

    def update(self, *args, **kw):
        for k, v in dict(*args, **kw).items():
            self[k] = v


class Graph(defaultdict):
    def __init__(self, edges):
        super().__init__(list)
        for a, b in edges:
            self[a].append(b)
            self[b].append(a)

    def walk(self, start):
        seen, todo = [start], [start]
        while todo:
            for n in self[todo.pop(0)]:
                if n not in seen:
                    seen.append(n)
                    todo.append(n)
        return seen


class Matrix(list):
    def __init__(self, rows):
        super().__init__([list(r) for r in rows])

    def __mul__(self, other):
        return Matrix([[sum(a * b for a, b in zip(r, c)) for c in zip(*other)] for r in self])

    def __getitem__(self, key):
        if isinstance(key, tuple):
            r, c = key
            return super().__getitem__(r)[c]
        return super().__getitem__(key)


t = TypedList([1, 2])
t.append(3)
t.extend([4, 5])
try:
    t.append("x")
except TypeError as e:
    print("refused:", e)
print(t, sum(t), t[-1], t[::2], max(t))
h = History(3, "ab")
for c in "xyz":
    h.append(c)
print(h, len(h), h.limit, "".join(h))
n = NoInit("bag").add(3).add(1).add(2)
n.sort()
print(n, n.name, n.pop(), n.pop(0), n)
n.insert(0, 7)
n.reverse()
heapq.heapify(n)
heapq.heappush(n, 0)
print(n, heapq.heappop(n))
random.seed(3)
deck = NoInit("deck")
deck.extend(range(10))
random.shuffle(deck)
print(deck, random.choice(deck) in deck)
inv = Inventory()
inv.add("nut", 5)
inv.add("bolt")
inv.remove("nut", 2)
try:
    inv.remove("bolt", 3)
except ValueError as e:
    print(e)
try:
    inv.remove("gear")
except KeyError as e:
    print("KeyError", e)
both = inv + {"nut": 1, "cog": 4}
print(inv, inv.total, both, type(both).__name__, both.total)
print(inv | {"x": 1}, {"x": 1} | inv, {**inv, "q": 0}, dict(inv))
inv |= {"rod": 2}
print(sorted(inv), inv.pop("rod"), inv.pop("rod", None), inv.setdefault("nut", 9), inv.setdefault("new", 9))
for k, v in inv.items():
    print(k, v, end="; ")
print()
reg = Registry()


@reg.register("double")
def double(x):
    return 2 * x


@reg.register("square")
def square(x):
    return x * x


print([reg[name](7) for name in sorted(reg)], "double" in reg, list(reg.keys()))
kd = KeyDefault()
print(kd["abc"], kd["hello"], sorted(kd.items()))
od = Ordered([("z", 1), ("a", 2)])
od["m"] = 3
od.move_to_end("z")
print(od, od.first(), od.popitem(), od.popitem(last=False), od)
lg = Logged()
lg["a"] = 1
lg.update({"b": 2}, c=3)
lg.update([("d", 4)])
print(lg, lg.log)
g = Graph([(1, 2), (2, 3), (4, 5), (3, 1)])
print(g.walk(1), g.walk(4), len(g), dict(g))
m = Matrix([(1, 2), (3, 4)])
print(m * m, m[1, 0], m[0], (m * [[1, 0], [0, 1]]) == m)
c1, c2 = copy.copy(inv), copy.deepcopy(m)
c1["only"] = 1
c2[0][0] = 99
print(type(c1).__name__, c1, inv, type(c2).__name__, c2, m)
print(json.dumps({"t": t, "inv": inv}), str(t), repr(inv), f"{t}")
pprint.pprint(inv)
things = [t, inv, 3, [1], {"a": 2}]
for x in things:
    if isinstance(x, dict):
        print("dict", sorted(x), len(x))
    elif isinstance(x, list):
        print("list", x[0], len(x), [y for y in x])
    else:
        print(x)
print(things[0] == [1, 2, 3, 4, 5], [1, 2, 3, 4, 5] == things[0], things[1] == dict(inv), t == TypedList([1, 2, 3, 4, 5]))
a, b, *rest = t
print(a, b, rest, [*t, 0], (*t,), list(enumerate(t))[:2], list(zip(t, h)), set(t) == {1, 2, 3, 4, 5})
t.clear()
print(t, bool(t), not inv)
