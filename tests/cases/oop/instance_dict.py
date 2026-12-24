import copy, json
from dataclasses import dataclass, field
class Base:
    kind = "base"
    def __init__(self, name):
        self.name = name
        self.tags = []
        self._setup()
    def _setup(self):
        self.level = 1
    def __repr__(self):
        return f"{type(self).__name__}({', '.join(f'{k}={v!r}' for k, v in vars(self).items())})"
    def __eq__(self, other):
        return type(self) is type(other) and self.__dict__ == other.__dict__
    def to_dict(self):
        return dict(self.__dict__)
    def grow(self):
        self.level += 1
class Sub(Base):
    def __init__(self, name, size=2.5):
        self.size = size
        super().__init__(name)
        if size > 2: self.big, self.__secret = True, 1
        else:
            self.big = False
            self.__secret = "x"
@dataclass
class Point:
    x: int
    y: float = 1.5
    tags: list[str] = field(default_factory=list)
    total: float = field(init=False)
    def __post_init__(self): self.total = self.x + self.y
class Err(Exception):
    def __init__(self, msg, code):
        super().__init__(msg); self.code = code
class Empty: pass
b, s = Base("b"), Sub("s")
print(b, s, b == Base("b"), b == s, b == Base("c"), s == Sub("s"), Sub("s", 1))
d = s.to_dict(); d["extra"] = 1; print(d, s)
b.grow(); b.tags.append("t"); print(vars(b), len(vars(b)), "name" in vars(b), vars(b)["level"], b.__dict__.get("nope", 3), sorted(vars(s)))
print(vars(Point(1)), vars(Err("m", 5)), vars(Empty()), Point(2).__dict__ | {"z": 1}, {**vars(Point(3)), "x": 0})
print(json.dumps(vars(Point(4, tags=["a"]))), json.dumps({"p": Point(1), "b": b}, default=lambda o: o.__dict__), json.dumps([Point(1)], default=vars))
for k, v in vars(b).items():
    if k == "name": b.level = 99
    print(k, v)
for x in (b, Point(1), Empty(), Err("a", 1), 3, "s"):
    try: print(vars(x))
    except TypeError as e: print("TypeError:", e)
c = copy.copy(b); print(vars(c)); print(f"{c.__dict__}", [k for k in vars(c)], list(vars(c).values()), str(vars(c)))
if not vars(Empty()): print("empty")
e = copy.deepcopy(s); print(e.__dict__ == s.__dict__, max(vars(e), key=len))
