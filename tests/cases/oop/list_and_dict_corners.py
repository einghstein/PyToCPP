"""Corner cases of classes based on list and dict."""
import copy


class Stack(list):
    pass


class Queue(list):
    def first(self):
        return self[0]


class Conf(dict):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.name = "conf"


def kind(x):
    match x:
        case []:
            return "empty"
        case [a]:
            return f"one {a}"
        case [a, *rest]:
            return f"{a} then {rest}"
        case {"k": v}:
            return f"k={v}"
        case _:
            return "other"


s = Stack([1, 2])
q = Queue([1, 2])
c = Conf(k=5, z=1)
print(s == q, s != q, s == [1, 2], [1, 2] == q, s < Queue([1, 3]))
for x in (s, q, c, Stack(), Stack([7]), [3, 4], {"k": 1}, "ab"):
    print(kind(x))
match s:
    case [a, b]:
        print("static", a, b)
    case _:
        print("static no")
match c:
    case {"k": v, **rest}:
        print("static", v, rest)
    case _:
        print("static no")
print(vars(c), c.name)
d = copy.copy(c)
d["new"] = 1
print(c, d, type(d).__name__, d.name)
e = copy.deepcopy(s)
e.append(3)
print(s, e)
print(isinstance(s, list), isinstance(c, dict), isinstance(s, Queue), bool(Stack()), len(c))
