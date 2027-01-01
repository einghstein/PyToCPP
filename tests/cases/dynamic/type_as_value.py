from collections import Counter, OrderedDict
import datetime
x = 5
print(type(x), type("s"), type([1]), type(None), type(1.5), type(True), type((1,)), type({1}), type({}), type(Counter()), type(datetime.date(2020, 1, 1)), type(b"a"), type(range(3)))
t = type(x); print(t is int, t == int, t("7"), {type(1): "i", type("a"): "s"}[type(2)], t != str, t is not int)
class A:
    def __repr__(self): return "A()"
class B(A):
    def clone(self): return type(self)()
b = B(); print(type(b) is B, type(b.clone()).__name__, type(b) == A, isinstance(b.clone(), A), type(b))
kinds = {int: "int", str: "str", list: "list", B: "bee"}
for v in (1, "a", [2], 2.5, b): print(kinds.get(type(v), "other"), end=" ")
print([type(v).__name__ for v in (1, "a", None, b, 1.5, True, (1,), {1}, {})])
print(f"{type(x)}", str(type(b)), repr(type(3.5)), f"{type(b).__name__!r:>6}", b.__class__, type(b).__qualname__)
classes = [A, B]; print([k.__name__ for k in classes], issubclass(B, A), type(b) in classes, type(3) in classes, type(b) in {A, B})
def same(a, b): return type(a) is type(b), type(a) == type(b)
print(same(1, 2), same(1, 2.0), same(b, B()), same([1], ["a"]))
types = {type(v) for v in (1, 2, "a", 2.5, b, B(), None)}; print(len(types), sorted(t.__name__ for t in types))
def need(v, kind):
    if type(v) != kind: raise TypeError(f"want {kind.__name__}, got {type(v)}")
    return v
print(need(3, int))
try: need("3", int)
except TypeError as e: print(e)
try: raise KeyError("k")
except Exception as e: print(type(e), type(e).__name__, e.__class__ is KeyError)
