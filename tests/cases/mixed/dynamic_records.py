from collections import namedtuple
from dataclasses import dataclass, field


class Money:
    def __init__(self, v):
        self.v = v

    def __format__(self, spec):
        return f"<{self.v}|{spec}>"

    def __str__(self):
        return "str-money"


@dataclass
class A:
    n: int = 1
    xs: list = field(default_factory=lambda: [1])
    name: str = "a" + "b"


P = namedtuple("P", "x y")

x = None
try:
    x.total()
except AttributeError as e:
    print(e)
try:
    x.size
except AttributeError as e:
    print(e)
things = [Money(5), 3, None, "s"]
for t in things:
    print(f"{t}", f"{t!s:>10}", "{}".format(t), format(t))
print(f"{things[0]:abc}", f"{things[1]:04d}", format(things[0], "x"))
print(A(**{"xs": [2]}), A(**{"n": 5}), A(**{"name": "q", "xs": [3]}))
try:
    print(A(**{"zz": 1}))
except TypeError as e:
    print(e)
p = P(1, 2)
q = [p, 4]
print(q[0]._replace(y=9), q[0]._asdict(), q[0].x)
for item in q:
    if item != 4:
        print(item._replace(x=0), item._fields, item.count(1))
p = 5
print(p)


class Counter2:
    made = 0

    @classmethod
    def next(cls):
        cls.made += 1
        return cls.made


def new_id():
    return Counter2.next()


@dataclass
class Row:
    label: str
    id: int = field(default_factory=new_id)
    scale: float = -1.5
    tags: list = field(default_factory=list)


class Plain:
    def __init__(self, a, b=(1, 2), *, c=-3, d):
        self.all = (a, b, c, d)


rows = [Row(**r) for r in ({"label": "a"}, {"label": "b", "id": 50}, {"label": "c", "tags": ["t"]})]
print(rows, Counter2.made)
print(Plain(**{"a": 1, "d": 2}).all, Plain(*[7, 8], **{"d": 9, "c": 0}).all)
try:
    Plain(**{"a": 1})
except TypeError as e:
    print(e)
point = q[0]
three, four, none = list(range(3)), [i for i in range(4)], {}
for action in (lambda: P(*three), lambda: P(**{"x": 1}), lambda: A(*four), lambda: Row(**none)):
    try:
        print(action())
    except (TypeError, AttributeError) as e:
        print(type(e).__name__, e)
for item in q:
    if item != 4:
        try:
            item.x = 50
        except AttributeError as e:
            print(e)
        print(item, item.index(2))
