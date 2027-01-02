import json
from collections import OrderedDict, defaultdict
class Stack(list):
    def push(self, item):
        self.append(item)
    def peek(self):
        if not self:
            raise IndexError("peek from empty stack")
        return self[-1]
    @property
    def is_empty(self):
        return len(self) == 0

class CaseInsensitiveDict(dict):
    def __init__(self, data=None):
        super().__init__()
        for k, v in (data or {}).items():
            self[k] = v
    def __setitem__(self, key, value):
        super().__setitem__(key.lower(), value)
    def __getitem__(self, key):
        return super().__getitem__(key.lower())
    def __contains__(self, key):
        return super().__contains__(key.lower())
    def get(self, key, default=None):
        return super().get(key.lower(), default)

class LRUCache(OrderedDict):
    def __init__(self, maxsize=3):
        super().__init__()
        self.maxsize = maxsize
    def __getitem__(self, key):
        value = super().__getitem__(key)
        self.move_to_end(key)
        return value
    def __setitem__(self, key, value):
        if key in self:
            self.move_to_end(key)
        super().__setitem__(key, value)
        if len(self) > self.maxsize:
            oldest = next(iter(self))
            del self[oldest]

class Tree(defaultdict):
    def __init__(self):
        super().__init__(Tree)

class Missing(dict):
    def __missing__(self, key):
        return "{" + key + "}"

class Counts(dict):
    pass

s = Stack()
for i in range(4):
    s.push(i * i)
print(s, len(s), s.peek(), s.pop(), s.is_empty)
print(isinstance(s, list), type(s).__name__, sum(s), sorted(s, reverse=True))
s2 = Stack([1, 2, 3])
print(s2 == [1, 2, 3], s2 + [4], s2[1:], [0] + s2, s2 * 2, s2 != s, s < s2)
s2 += [9]
s2.extend(s)
s2[0] = 100
del s2[1]
print(s2, 9 in s2, s2.index(9), [x for x in s2 if x > 3], list(reversed(s2)), bool(Stack()))
h = CaseInsensitiveDict({"Content-Type": "text/html"})
h["X-Len"] = "12"
print(h["CONTENT-TYPE"], h.get("x-len"), h.get("zz"), "content-type" in h, h)
print(dict(h), json.dumps(h), {**h}, h.items(), list(h))
c = LRUCache(2)
c["a"] = 1
c["b"] = 2
c["a"]
c["c"] = 3
print(list(c), dict(c.items()), len(c))
m = Missing(name="x")
print(m["name"], m["other"], m.get("other"), "{name} {other}".format_map(m), "%(name)s" % m)
t = Tree()
t["a"]["b"]["c"]
t["a"]["d"]
print(json.dumps(t), len(t["a"]))
n = Counts()
for w in "a b a c b a".split():
    n[w] = n.get(w, 0) + 1
n["z"] = 0
n["z"] += 5
print(n, max(n, key=n.get), sorted(n.items()), n == {"a": 3, "b": 2, "c": 1, "z": 5}, type(n) is dict, type(n) == Counts)
try:
    hash(n)
except TypeError as e:
    print(e)
def show(x):
    if isinstance(x, dict):
        return "dict " + str(len(x))
    if isinstance(x, list):
        return "list " + str(len(x))
    return "other"
print(show(n), show(s2), show(5), show([1]), show({}))
