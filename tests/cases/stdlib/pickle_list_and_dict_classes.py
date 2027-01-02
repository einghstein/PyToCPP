"""pickle with classes based on list and dict."""
import pickle
class Stack(list):
    def top(self): return self[-1]
class Conf(dict):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.path = "x.ini"
class Lower(dict):
    def __setitem__(self, k, v): super().__setitem__(k.lower(), v)
class Holder:
    def __init__(self): self.s = Stack([Stack([1]), "a"]); self.c = Conf(z=Stack())
for x in (Stack([1, 2]), Conf(a=1), Stack()):
    y = pickle.loads(pickle.dumps(x)); print(type(y).__name__, y, len(y), y == x)
h = pickle.loads(pickle.dumps(Holder())); print(h.s.top(), type(h.s[0]).__name__, h.s, h.c, type(h.c["z"]).__name__, h.c.path)
h.s.append(5); print(h.s.top(), len(h.s))
l = Lower(); l["A"] = 1; print(l)
