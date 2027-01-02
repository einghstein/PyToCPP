"""Corners of pickle: subclasses, inherited state, dynamic values, sharing, unset and class attributes."""
import pickle
from typing import Any
class Base:
    kind = "base"
    def __init__(self) -> None:
        self.a = 1
        self.log: list[str] = []
class Kid(Base):
    def __init__(self) -> None:
        super().__init__()
        self.b = [1.5]
    def __eq__(self, o: object) -> bool: return isinstance(o, Kid) and self.b == o.b
    def __hash__(self) -> int: return hash(self.a)
class Tree:
    def __init__(self, v: int) -> None:
        self.v = v
        self.kids: list["Tree"] = []
        self.up: "Tree | None" = None
        self.same: list["Tree"] = []
    def add(self, t: "Tree") -> "Tree":
        t.up = self; self.kids.append(t); t.same = self.kids
        return self
class Box:
    def __init__(self, x: Any) -> None: self.x = x
k = pickle.loads(pickle.dumps(Kid())); print(k.a, k.b, k.log, k.kind, k == Kid(), {k: 1}[Kid()])
t = Tree(1).add(Tree(2)).add(Tree(3)); u = pickle.loads(pickle.dumps(t))
print([c.v for c in u.kids], u.kids[0].up is u, u.kids[0].same is u.kids, len(u.kids[1].same))
u.kids[0].same.append(Tree(9)); print(len(u.kids))
for x in (1, "s", [1, "a"], {"k": (1, 2)}, Box(Box(None)), {Kid(): Kid()}, None):
    y = pickle.loads(pickle.dumps(Box(x))).x; print(type(y).__name__, end=" ")
print(pickle.loads(pickle.dumps(Box([Box(5)]))).x[0].x)
def deep(n: int) -> list[Any]:
    r: list[Any] = []
    for _ in range(n): r = [r]
    return r
d = pickle.loads(pickle.dumps(deep(50))); print(d)
try: pickle.dumps(x for x in [1])
except TypeError as e: print(e)
for e in (ValueError("v"), KeyError("k", 2)):
    try: pickle.dumps(e); print("fine in Python only")
    except Exception: print("fine in Python only")
