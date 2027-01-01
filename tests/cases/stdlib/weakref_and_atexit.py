import atexit
import weakref
from weakref import WeakKeyDictionary, WeakSet, WeakValueDictionary, finalize
class Node:
    def __init__(self, name, parent=None):
        self.name = name
        self.parent = weakref.ref(parent) if parent is not None else None
        self.kids = []
        if parent is not None: parent.kids.append(self)
    def path(self):
        up = self.parent() if self.parent is not None else None
        return (up.path() + "/" if up is not None else "") + self.name
    def __repr__(self): return f"Node({self.name})"
root = Node("root"); a = Node("a", root); b = Node("b", a)
print(b.path(), root.kids, a.parent() is root)
r = weakref.ref(root, lambda w: print("root died", w() is None))
print(r() is root, r().name, weakref.getweakrefcount(root), weakref.ref(a) is weakref.ref(a), r == weakref.ref(root))
root = None
print(r(), a.parent(), b.path())
cache = WeakValueDictionary()
def get(name):
    n = cache.get(name)
    if n is None: n = Node(name); cache[name] = n
    return n
x = get("x"); y = get("y"); print(get("x") is x, len(cache), sorted(cache), "y" in cache)
del y; print(len(cache), list(cache.items()), cache.get("y", "gone"))
try: cache["y"]
except KeyError as e: print("KeyError", e)
size = WeakKeyDictionary(); k = Node("k"); size[k] = 10; size[x] = 20; print(size[k], len(size), k in size, sorted(size.values()))
k = None; print(len(size), list(size.keys()))
s = WeakSet([x, a]); s.add(x); print(len(s), a in s, sorted(n.name for n in s)); s.discard(a); print(len(s))
@atexit.register
def bye(): print("bye")
atexit.register(print, "args", 1, sep="-")
f = finalize(x, print, "x finalized", 42); g = finalize(a, print, "a at the end"); print(f.alive, g.alive)
cache.clear(); s.clear(); x = None; print(f.alive, f())
h = finalize(b, lambda: "result"); print(h(), h.alive, h())
for bad in (5, "s", [1], {}, None):
    try: weakref.ref(bad)
    except TypeError as e: print(e)
class Dog:
    def __init__(self, n): self.n = n
    def __eq__(self, o): return isinstance(o, Dog) and self.n == o.n
    def __hash__(self): return hash(self.n)
d1, d2 = Dog(1), Dog(1); print(weakref.ref(d1) == weakref.ref(d2), {weakref.ref(d1): 5}[weakref.ref(d2)], repr(weakref.ref(d1))[:13])
print("end")
